import uuid

from fastapi.testclient import TestClient

from app.main import app
from tests.test_phase5 import USER

OTHER = {"email": "veli@example.com", "username": "veli", "password": "baska-parola"}


def _two_members(client, db):
    """client = admin (ilk üye), other = sıradan üye."""
    client.post("/auth/register", data=USER)
    db.users[0]["is_admin"] = True
    other = TestClient(app, follow_redirects=False)
    other.post("/auth/register", data=OTHER)
    return other


def test_admin_panel_is_hidden_and_hides_email(client, db):
    other = _two_members(client, db)
    assert other.get("/admin").status_code == 404
    assert other.post(f"/admin/users/{db.users[0]['id']}", data={"action": "ban"}).status_code == 404
    page = client.get("/admin")
    assert "@veli" in page.text and OTHER["email"] not in page.text


def test_ban_ends_session_and_blocks_login(client, db):
    other = _two_members(client, db)
    veli = db.users[1]["id"]
    assert client.post(f"/admin/users/{veli}", data={"action": "ban"}).status_code == 303
    assert other.get("/create").status_code == 303
    login = other.post("/auth/login", data={"identifier": "veli", "password": OTHER["password"]})
    assert login.status_code == 403 and "engellendi" in login.text
    own = client.post(f"/admin/users/{db.users[0]['id']}", data={"action": "ban"})
    assert own.status_code == 400


def test_admin_deletes_others_content_member_cannot(client, db):
    other = _two_members(client, db)
    poll = db.add_poll("x", "Silinecek mi?", ["a", "b"])
    other.post(f"/api/polls/{poll['id']}/comments", json={"body": "selam"})
    comment = db.comments[0]["id"]
    third = TestClient(app, follow_redirects=False)
    third.post("/auth/register", data={**OTHER, "email": "c@example.com", "username": "ucuncu"})
    assert third.delete(f"/api/comments/{comment}").status_code == 403
    assert client.delete(f"/api/comments/{comment}").status_code == 204
    assert other.delete(f"/api/polls/{poll['id']}").status_code == 403
    assert client.delete(f"/api/polls/{poll['id']}").status_code == 204
    assert client.delete(f"/api/comments/{uuid.uuid4()}").status_code == 404


def test_password_change_revokes_other_sessions(client, db):
    client.post("/auth/register", data=USER)
    second = TestClient(app, follow_redirects=False)
    second.post("/auth/login", data={"identifier": USER["username"], "password": USER["password"]})
    form = {"current_password": "yanlis", "new_password": "yepyeni-parola"}
    assert client.post("/hesap/parola", data=form).status_code == 400
    form["current_password"] = USER["password"]
    assert client.post("/hesap/parola", data=form).status_code == 303
    assert client.get("/hesap").status_code == 200
    assert second.get("/hesap").status_code == 303
    old = second.post("/auth/login", data={"identifier": USER["username"], "password": USER["password"]})
    assert old.status_code == 401


def test_login_is_rate_limited(client, db):
    data = {"identifier": "kimse", "password": "x"}
    codes = [client.post("/auth/login", data=data).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
