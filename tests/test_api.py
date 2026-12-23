import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from os import environ
from threading import Event, Thread

import psycopg
from fastapi.testclient import TestClient

from app import chat
from app.main import app
from app.auth import sessions
from app.auth import current_user
from app.db import connect


def signed_in(name):
    client = TestClient(app, base_url="https://testserver")
    data = {"username": name, "password": "test-password"}
    assert client.post("/api/register", json=data).status_code == 201
    assert client.post("/api/register", json=data).status_code == 409
    assert client.post("/api/login", json={**data, "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/login", json=data).status_code == 200
    assert client.get("/api/me").json()["username"] == name
    return client


def test_redaction():
    r = TestClient(app).post("/api/register", json={"username": "xyz", "password": "short"})
    assert r.status_code == 422 and "short" not in r.text


def test_logout():
    c = signed_in("logout")
    token = c.cookies["sid"]
    assert c.post("/api/logout").status_code == 204
    c.cookies.set("sid", token)
    assert c.get("/api/chats").status_code == 401


def test_expired():
    c = signed_in("expired")
    path = "/api/chats/" + c.post("/api/chats").json()["id"]
    sessions[c.cookies["sid"]] = ("expired", 0)
    assert c.get(path).status_code == 401
    assert c.post("/api/login", json={"username": "expired", "password": "test-password"}).status_code == 200
    assert c.get(path).status_code == 200


def test_conversations(caplog):
    caplog.set_level(logging.INFO, logger=chat.logger.name)
    c = signed_in("alice")
    path = "/api/chats/" + c.post("/api/chats").json()["id"]
    turns = path + "/turns"
    assert c.post(turns, json={"text": " "}).status_code == 422
    r = c.post(turns, json={"text": "첫 질문"})
    assert r.status_code == 201
    assert r.json()["answer"] == "[모의 응답] 1번째 질문을 받았습니다."
    first_created_at = r.json()["created_at"]
    assert datetime.fromisoformat(first_created_at).utcoffset() is not None
    r = c.post(turns + "/stream", json={"text": "FastAPI 소개"})
    assert r.status_code == 200
    assert [json.loads(line) for line in r.iter_lines()] == [
        {"type": "delta", "text": "[모의 응답] "},
        {"type": "delta", "text": "2번째 질문을 받았습니다."},
        {"type": "done"},
    ]
    saved = c.get(path).json()["turns"]
    assert len(saved) == 2
    assert saved[0]["created_at"] == first_created_at
    assert datetime.fromisoformat(saved[1]["created_at"]) >= datetime.fromisoformat(first_created_at)
    assert sum(record.message.startswith("turn_save_success") for record in caplog.records) == 2
    assert c.get("/api/chats?q=fastapi").json()[0]["title"] == "첫 질문"
    assert c.get("/api/chats?q=missing").json() == []
    other = signed_in("bob")
    assert other.get("/api/chats?q=fastapi").json() == []
    assert other.get(path).status_code == 404
    assert other.post(turns, json={"text": "침입"}).status_code == 404
    assert other.post(turns + "/stream", json={"text": "침입"}).status_code == 404


def test_provider_failure_does_not_save_turn(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger=chat.logger.name)
    c = signed_in("provider_error")
    path = "/api/chats/" + c.post("/api/chats").json()["id"]
    monkeypatch.setenv("CHAT_PROVIDER_URL", "invalid-url")
    r = c.post(path + "/turns", json={"text": "저장하지 않을 질문"})
    assert r.status_code == 502
    assert c.get(path).json()["turns"] == []
    assert "chat_request_received" in caplog.text
    assert "chat_provider_failure" in caplog.text
    assert "저장하지 않을 질문" not in caplog.text


def test_stream_reports_db_commit_failure(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger=chat.logger.name)
    client = signed_in("commit_failure")
    path = "/api/chats/" + client.post("/api/chats").json()["id"]

    class FailingCommit(psycopg.Connection):
        def __exit__(self, *exc):
            self.rollback()
            super().__exit__(*exc)
            raise psycopg.OperationalError("simulated commit failure")

    original_save = chat.save_turn

    def failing_save(*args):
        with monkeypatch.context() as patch:
            patch.setattr(chat, "connect", lambda: FailingCommit.connect(environ["DATABASE_URL"]))
            return original_save(*args)

    monkeypatch.setattr(chat, "save_turn", failing_save)
    response = client.post(path + "/turns/stream", json={"text": "저장 실패 확인"})
    events = [json.loads(line) for line in response.iter_lines()]
    assert events[-1] == {"type": "error", "detail": chat.SAVE_FAILURE}
    assert client.get(path).json()["turns"] == []
    assert "turn_save_failure" in caplog.text
    assert "turn_save_success" not in caplog.text
    assert "저장 실패 확인" not in caplog.text


def test_external_provider(monkeypatch):
    requests = []
    contexts = {}
    streaming = Event()
    finish = Event()

    class ChatEndpoint(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            accept = self.headers["Accept"]
            requests.append((self.path, self.headers.get("Authorization"), accept, payload))
            content_type = accept.split(",", 1)[0]
            if self.path == "/batch-only":
                content_type = "application/json"
            if self.path == "/stream-only":
                content_type = "application/x-ndjson"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            if payload["question"] == "Interrupted":
                self.wfile.write(b'{"type":"delta","text":"Partial"}\n')
                return
            context = contexts.setdefault(payload["session_id"], [])
            context.append(payload["question"])
            answer = f"External answer {len(context)}"
            if content_type == "application/json":
                self.wfile.write(json.dumps({"answer": answer}).encode())
                return
            self.wfile.write(b'{"type":"delta","text":"External "}\n')
            self.wfile.flush()
            if payload["question"] == "Hold stream":
                streaming.set()
                if not finish.wait(10):
                    return
            for event in ({"type": "delta", "text": f"answer {len(context)}"},
                          {"type": "done"}):
                self.wfile.write((json.dumps(event) + "\n").encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), ChatEndpoint) as endpoint:
        thread = Thread(target=endpoint.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{endpoint.server_port}"
            monkeypatch.setenv("CHAT_PROVIDER_URL", base_url + "/api/chat")
            monkeypatch.setenv("CHAT_PROVIDER_API_KEY", "test-key")
            client = signed_in("external_provider")
            first_id = client.post("/api/chats").json()["id"]
            second_id = client.post("/api/chats").json()["id"]
            first_path = "/api/chats/" + first_id
            second_path = "/api/chats/" + second_id
            result = client.post(first_path + "/turns", json={"text": "First"})
            assert result.status_code == 201 and result.json()["answer"] == "External answer 1"
            result = client.post(second_path + "/turns", json={"text": "Separate chat"})
            assert result.status_code == 201 and result.json()["answer"] == "External answer 1"
            stream = client.post(first_path + "/turns/stream", json={"text": "Follow-up"})
            assert stream.status_code == 200
            assert [json.loads(line) for line in stream.iter_lines()] == [
                {"type": "delta", "text": "External "},
                {"type": "delta", "text": "answer 2"},
                {"type": "done"},
            ]
            assert requests[1] == ("/api/chat", "Bearer test-key", "application/json, application/x-ndjson;q=0.9", {
                "session_id": second_id, "question": "Separate chat", "history": [],
            })
            assert requests[2] == ("/api/chat", "Bearer test-key", "application/x-ndjson, application/json;q=0.9", {
                "session_id": first_id,
                "question": "Follow-up",
                "history": [{"question": "First", "answer": "External answer 1"}],
            })
            interrupted = client.post(first_path + "/turns/stream", json={"text": "Interrupted"})
            events = [json.loads(line) for line in interrupted.iter_lines()]
            assert events[0] == {"type": "delta", "text": "Partial"}
            assert events[-1]["type"] == "error"
            assert len(client.get(first_path).json()["turns"]) == 2
            assert len(client.get(second_path).json()["turns"]) == 1
            assert len(client.get("/api/chats", params={"q": "External answer 2"}).json()) == 1
            with ThreadPoolExecutor(max_workers=1) as executor:
                pending = executor.submit(client.post, first_path + "/turns/stream", json={"text": "Hold stream"})
                try:
                    assert streaming.wait(5)
                    assert client.post(first_path + "/turns", json={"text": "Overlap"}).status_code == 409
                    assert client.post(second_path + "/turns", json={"text": "Continue"}).status_code == 201
                finally:
                    finish.set()
                assert json.loads(list(pending.result(timeout=5).iter_lines())[-1]) == {"type": "done"}
            count = len(requests)
            monkeypatch.setenv("CHAT_PROVIDER_URL", base_url + "/batch-only")
            batch = client.post(first_path + "/turns/stream", json={"text": "Show full answer"})
            assert batch.status_code == 200
            assert [json.loads(line) for line in batch.iter_lines()] == [
                {"type": "delta", "text": "External answer 4"},
                {"type": "done"},
            ]
            assert len(requests) == count + 1
            assert client.get(first_path).json()["turns"][-1]["answer"] == "External answer 4"

            monkeypatch.setenv("CHAT_PROVIDER_URL", base_url + "/stream-only")
            complete = client.post(second_path + "/turns", json={"text": "Collect answer"})
            assert complete.status_code == 201 and complete.json()["answer"] == "External answer 3"
            assert len(requests) == count + 2
        finally:
            endpoint.shutdown()
            thread.join()


def test_persistence():
    data = {"username": "persist", "password": "test-password"}
    with TestClient(app) as first:
        assert first.get("/health").status_code == 200
        assert first.post("/api/register", json=data).status_code == 201
        first.post("/api/login", json=data)
        path = "/api/chats/" + first.post("/api/chats").json()["id"]
        assert first.get(path).json()["turns"] == []
        first.post(path + "/turns", json={"text": "저장 확인 10%"})
    with TestClient(app) as second:
        assert second.post("/api/login", json=data).status_code == 200
        assert second.get(path).json()["turns"][0]["question"] == "저장 확인 10%"
        assert len(second.get("/api/chats", params={"q": "%"}).json()) == 1
        assert second.get("/api/chats", params={"q": "_"}).json() == []


def _seed_account_and_chat(username: str, turns: list[tuple[str, str]]) -> str:
    """테스트용 계정과 대화, 문답 데이터를 직접 DB에 삽입하고 chat_id를 반환"""
    chat_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            """
            INSERT INTO accounts (username, password_hash)
            VALUES (%s, 'test-hash')
            ON CONFLICT (username) DO NOTHING
            """,
            (username,),
        )
        db.execute(
            "INSERT INTO chats (id, owner) VALUES (%s, %s)",
            (chat_id, username),
        )
        for question, answer in turns:
            db.execute(
                "INSERT INTO turns (chat_id, question, answer) VALUES (%s, %s, %s)",
                (chat_id, question, answer),
            )
    return chat_id


def test_search_matches_question_and_answer_and_blank_query():
    user = "search_basic_user"
    chat_q = _seed_account_and_chat(
        user,
        [("도커 컴포즈 사용법 알려줘", "docker-compose up -d 로 실행합니다.")],
    )
    chat_a = _seed_account_and_chat(
        user,
        [("성능 개선 방법?", "PostgreSQL의 pg_trgm GIN 인덱스를 적용합니다.")],
    )
    empty_chat = _seed_account_and_chat(user, [])

    c = TestClient(app)
    app.dependency_overrides[current_user] = lambda: user
    try:
        # 1) 질문 본문 검색
        res_q = c.get("/api/chats", params={"q": "도커 컴포즈"})
        assert res_q.status_code == 200
        assert [row["id"] for row in res_q.json()] == [chat_q]

        # 2) 답변 본문 검색 (대소문자 무시 ILIKE 확인)
        res_a = c.get("/api/chats", params={"q": "PG_TRGM"})
        assert res_a.status_code == 200
        assert [row["id"] for row in res_a.json()] == [chat_a]

        # 3) 빈 검색어 / 공백만 있는 검색어 -> 전체 대화 반환
        res_blank = c.get("/api/chats", params={"q": "   "})
        assert res_blank.status_code == 200
        ids = {row["id"] for row in res_blank.json()}
        assert {chat_q, chat_a, empty_chat}.issubset(ids)

        # 빈 대화방의 기본 제목 확인
        titles = {row["id"]: row["title"] for row in res_blank.json()}
        assert titles[empty_chat] == "새 대화"
    finally:
        app.dependency_overrides.pop(current_user, None)

def test_search_escapes_like_wildcards_and_isolates_owners():
    alice = "search_alice"
    bob = "search_bob"

    chat_percent = _seed_account_and_chat(
        alice,
        [("진행률이 100% 완료됐어", "좋습니다.")],
    )
    chat_plain_100 = _seed_account_and_chat(
        alice,
        [("점수가 100점 나왔어", "축하합니다.")],
    )
    chat_underscore = _seed_account_and_chat(
        alice,
        [("user_id 컬럼 확인", "외래키로 연결되어 있습니다.")],
    )
    chat_other_word = _seed_account_and_chat(
        alice,
        [("userXid 오타 확인", "수정하세요.")],
    )
    # 다른 사용자(bob)의 대화 - 같은 키워드를 포함
    _seed_account_and_chat(
        bob,
        [("비밀 키워드 100% user_id", "타인의 대화 내용입니다.")],
    )

    c = TestClient(app)
    app.dependency_overrides[current_user] = lambda: alice
    try:
        # 1) '%'는 와일드카드가 아닌 실제 문자 '%'로만 매칭되어야 함
        res_pct = c.get("/api/chats", params={"q": "100%"})
        assert res_pct.status_code == 200
        pct_ids = [row["id"] for row in res_pct.json()]
        assert pct_ids == [chat_percent]
        assert chat_plain_100 not in pct_ids

        # 2) '_'는 아무 1글자가 아닌 실제 문자 '_'로만 매칭되어야 함
        res_und = c.get("/api/chats", params={"q": "user_id"})
        assert res_und.status_code == 200
        und_ids = [row["id"] for row in res_und.json()]
        assert und_ids == [chat_underscore]
        assert chat_other_word not in und_ids

        # 3) 소유자 격리: alice 검색 시 bob의 대화는 절대 나오면 안 됨
        res_iso = c.get("/api/chats", params={"q": "비밀 키워드"})
        assert res_iso.status_code == 200
        assert res_iso.json() == []
    finally:
        app.dependency_overrides.pop(current_user, None)
