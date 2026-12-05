from fastapi.testclient import TestClient

from app.main import app
from tests.test_account import OTHER
from tests.test_phase5 import USER


def test_guests_cannot_see_or_write(client, db):
    assert client.get("/sohbet").headers["location"] == "/login?next=/sohbet"
    assert client.get("/api/chat").status_code == 401
    assert client.post("/api/chat", json={"body": "selam"}).status_code == 401


def test_send_list_delete(client, db):
    client.post("/auth/register", data=USER)
    other = TestClient(app, follow_redirects=False)
    other.post("/auth/register", data=OTHER)
    assert client.get("/sohbet").status_code == 200
    assert client.post("/api/chat", json={"body": "  "}).status_code == 400
    assert client.post("/api/chat", json={"body": "x" * 301}).status_code == 400
    assert client.post("/api/chat", json={"body": "merhaba"}).status_code == 201

    response = other.get("/api/chat")
    [message] = response.json()["messages"]
    assert message["body"] == "merhaba" and not message["mine"] and not message["can_delete"]
    assert USER["email"] not in response.text

    assert other.delete(f"/api/chat/{message['id']}").status_code == 403
    assert client.delete(f"/api/chat/{message['id']}").status_code == 204
    assert other.get("/api/chat").json() == {"messages": []}


def test_flood_is_limited(client, db):
    client.post("/auth/register", data=USER)
    codes = [client.post("/api/chat", json={"body": "a"}).status_code for _ in range(11)]
    assert codes == [201] * 10 + [429]
