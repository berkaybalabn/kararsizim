from tests.test_phase5 import USER


def _poll(db):
    return db.add_poll("yazar", "Ne yapsam?", ["a", "b"])


def _post(client, poll, body):
    return client.post(f"/api/polls/{poll['id']}/comments", json={"body": body})


def test_guest_can_read_but_not_comment(client, db):
    poll = _poll(db)
    assert _post(client, poll, "selam").status_code == 401
    page = client.get(f"/polls/{poll['id']}/comments")
    assert "giriş yap" in page.text and "data-comment-form" not in page.text


def test_member_gets_one_escaped_comment(client, db):
    poll = _poll(db)
    client.post("/auth/register", data=USER)
    assert "data-comment-form" in client.get(f"/polls/{poll['id']}/comments").text
    assert _post(client, poll, "   ").status_code == 400
    assert _post(client, poll, "x" * 281).status_code == 400
    assert _post(client, poll, "<b>bence a</b>").status_code == 201
    assert _post(client, poll, "ikinci").status_code == 409
    page = client.get(f"/polls/{poll['id']}/comments").text
    assert "&lt;b&gt;bence a&lt;/b&gt;" in page and f"@{USER['username']}" in page
    assert "data-comment-form" not in page and USER["email"] not in page
    assert "data-comment-count>1<" in client.get("/").text


def test_comment_on_missing_poll_is_404(client, db):
    client.post("/auth/register", data=USER)
    missing = {"id": "00000000-0000-0000-0000-000000000000"}
    assert _post(client, missing, "selam").status_code == 404
