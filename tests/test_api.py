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
    for message in ["첫 질문", "FastAPI 소개"]:
        r = c.post(turns, json={"text": message})
        assert r.status_code == 201 and "모의" in r.json()["answer"]
    assert len(c.get(path).json()["turns"]) == 2
    assert c.get("/api/chats?q=fastapi").json()[0]["title"] == "첫 질문"
    assert c.get("/api/chats?q=missing").json() == []
    other = signed_in("bob")
    assert other.get("/api/chats?q=fastapi").json() == []
    assert other.get(path).status_code == 404
    assert other.post(turns, json={"text": "침입"}).status_code == 404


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
