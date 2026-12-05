from fastapi.testclient import TestClient

from app.main import app
from tests.test_account import OTHER
from tests.test_articles import FORM
from tests.test_phase5 import USER


def _two(client):
    client.post("/auth/register", data=USER)
    other = TestClient(app, follow_redirects=False)
    other.post("/auth/register", data=OTHER)
    return other


def _unread(who):
    return who.get("/api/notifications/count").json()["unread"]


def test_comment_notifies_owner_once_and_page_marks_read(client, db):
    other = _two(client)
    client.post("/polls/create", data={"question": "Bildirim testi?", "choices": ["a", "b"]})
    poll = db.polls[-1]
    client.post(f"/api/polls/{poll['id']}/comments", json={"body": "kendi yorumum"})
    assert db.notifications == []
    other.post(f"/api/polls/{poll['id']}/comments", json={"body": "selam"})
    assert _unread(client) == 1 and _unread(other) == 0

    page = client.get("/bildirimler")
    assert "member--unread" in page.text and "@veli" in page.text and OTHER["email"] not in page.text
    assert _unread(client) == 0


def test_only_milestones_notify(client, db):
    _two(client)
    client.post("/polls/create", data={"question": "Oy eşiği?", "choices": ["a", "b"]})
    poll = db.polls[-1]
    vote = {"choice_id": poll["choices"][0]["id"]}
    for _ in range(6):
        TestClient(app).post(f"/api/polls/{poll['id']}/vote", json=vote)
    assert [n["ref"] for n in db.notifications] == [f"votes:{poll['id']}:5"]


def test_articles_collapse_into_one(client, db):
    other = _two(client)
    db.users[0]["is_columnist"] = True
    client.post("/yazilar", data=FORM)
    client.post("/yazilar", data={**FORM, "title": "İkinci yazım"})
    assert _unread(other) == 1 and _unread(client) == 0
    assert "İkinci yazım" in other.get("/bildirimler").text


def test_guest_has_no_notifications(client, db):
    assert client.get("/bildirimler").status_code == 303
    assert client.get("/api/notifications/count").status_code == 401
