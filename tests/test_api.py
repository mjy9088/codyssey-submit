import json
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

from fastapi.testclient import TestClient

from app.main import app
from app.auth import sessions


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
    sessions[c.cookies["sid"]] = ("expired", 0)
    assert c.post("/api/chats").status_code == 401


def test_conversations():
    c = signed_in("alice")
    path = "/api/chats/" + c.post("/api/chats").json()["id"]
    turns = path + "/turns"
    assert c.post(turns, json={"text": " "}).status_code == 422
    r = c.post(turns, json={"text": "첫 질문"})
    assert r.status_code == 201
    assert r.json()["answer"] == "[모의 응답] 1번째 질문을 받았습니다."
    r = c.post(turns + "/stream", json={"text": "FastAPI 소개"})
    assert r.status_code == 200
    assert [json.loads(line) for line in r.iter_lines()] == [
        {"type": "delta", "text": "[모의 응답] "},
        {"type": "delta", "text": "2번째 질문을 받았습니다."},
        {"type": "done"},
    ]
    assert len(c.get(path).json()["turns"]) == 2
    assert c.get("/api/chats?q=fastapi").json()[0]["title"] == "첫 질문"
    assert c.get("/api/chats?q=missing").json() == []
    other = signed_in("bob")
    assert other.get("/api/chats?q=fastapi").json() == []
    assert other.get(path).status_code == 404
    assert other.post(turns, json={"text": "침입"}).status_code == 404
    assert other.post(turns + "/stream", json={"text": "침입"}).status_code == 404


def test_provider_failure_does_not_save_turn(monkeypatch):
    c = signed_in("provider_error")
    path = "/api/chats/" + c.post("/api/chats").json()["id"]
    monkeypatch.setenv("CHAT_PROVIDER_URL", "invalid-url")
    r = c.post(path + "/turns", json={"text": "저장하지 않을 질문"})
    assert r.status_code == 502
    assert c.get(path).json()["turns"] == []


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
