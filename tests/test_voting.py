import uuid

import pytest
from fastapi.testclient import TestClient

from app import security
from app.main import app

USER = {"email": "ayse@example.com", "username": "ayse_1", "password": "gizli-parola"}


@pytest.fixture
def poll(db):
    return db.add_poll("veli", "Sinema mı restoran mı?", ["Sinema", "Restoran"])


def vote(client, poll, index=0):
    return client.post(
        f"/api/polls/{poll['id']}/vote", json={"choice_id": poll["choices"][index]["id"]}
    )


def guest_id_of(client):
    return security.read_guest_cookie(client.cookies.get("guest_id"))


def test_first_visit_sets_signed_guest_cookie_once(client):
    first = client.get("/")
    cookie = first.headers["set-cookie"].lower()

    assert "guest_id=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert guest_id_of(client)
    assert "set-cookie" not in client.get("/").headers


def test_member_visit_sets_no_guest_cookie(client):
    client.post("/auth/register", data=USER)

    assert "set-cookie" not in client.get("/").headers


def test_guest_vote_response_contract(client, db, poll):
    response = vote(client, poll)  # cookie olmadan doğrudan oy

    assert response.status_code == 200
    assert "guest_id=" in response.headers["set-cookie"]
    first, second = poll["choices"]
    assert response.json() == {
        "status": "success",
        "poll_id": poll["id"],
        "selected_choice_id": first["id"],
        "total_votes": 1,
        "choices": [
            {"id": first["id"], "text": "Sinema", "votes": 1, "percentage": 100.0},
            {"id": second["id"], "text": "Restoran", "votes": 0, "percentage": 0.0},
        ],
    }
    (saved,) = db.votes
    assert saved["user_id"] is None and saved["guest_id"] == guest_id_of(client)


def test_percentages_are_rounded_to_one_decimal(db, poll):
    for index in (0, 0, 1):
        response = vote(TestClient(app), poll, index)

    assert [c["percentage"] for c in response.json()["choices"]] == [66.7, 33.3]
    assert response.json()["total_votes"] == 3


@pytest.mark.parametrize("member", [False, True])
def test_second_vote_conflicts(client, db, poll, member):
    if member:
        client.post("/auth/register", data=USER)
    assert vote(client, poll, 0).status_code == 200

    response = vote(client, poll, 1)

    assert response.status_code == 409
    assert response.json() == {"detail": "Bu ankete zaten oy verdiniz."}
    assert len(db.votes) == 1


def test_member_vote_records_user_and_browser(client, db, poll):
    client.post("/auth/register", data=USER)

    response = vote(client, poll)

    (saved,) = db.votes
    assert saved["user_id"] == db.users[0]["id"]
    assert saved["guest_id"] == guest_id_of(client)
    assert USER["email"] not in response.text


def test_logout_does_not_allow_second_vote(client, db, poll):
    client.post("/auth/register", data=USER)
    vote(client, poll, 1)
    client.post("/auth/logout")

    response = vote(client, poll, 0)

    assert response.status_code == 409
    assert len(db.votes) == 1


def test_guest_after_logout_sees_results_without_members_choice(client, poll):
    client.post("/auth/register", data=USER)
    vote(client, poll, 1)
    assert "✓" in client.get("/").text
    client.post("/auth/logout")

    page = client.get("/").text

    assert "poll--voted" in page and "data-choice-id" not in page
    assert "✓" not in page and "option--selected" not in page


def test_second_account_on_same_browser_can_vote(client, db, poll):
    client.post("/auth/register", data=USER)
    vote(client, poll)
    client.post("/auth/logout")
    client.post(
        "/auth/register",
        data={**USER, "email": "ikinci@example.com", "username": "ikinci"},
    )

    assert vote(client, poll, 1).status_code == 200
    assert len(db.votes) == 2


def test_forged_guest_cookie_gets_new_identity(client, db, poll):
    forged = str(uuid.uuid4())
    client.cookies.set("guest_id", f"{forged}.sahte")

    response = vote(client, poll)

    assert response.status_code == 200
    assert db.votes[0]["guest_id"] != forged


def test_choice_from_other_poll_is_rejected(client, db, poll):
    other = db.add_poll("veli", "Başka anket?", ["X", "Y"])

    response = client.post(
        f"/api/polls/{poll['id']}/vote", json={"choice_id": other["choices"][0]["id"]}
    )

    assert response.status_code == 400
    assert db.votes == []


def test_unknown_poll_is_404(client, db):
    response = client.post(
        f"/api/polls/{uuid.uuid4()}/vote", json={"choice_id": str(uuid.uuid4())}
    )

    assert response.status_code == 404


@pytest.mark.parametrize("body", [{}, {"choice_id": "uuid-degil"}])
def test_invalid_body_is_422(client, poll, body):
    assert client.post(f"/api/polls/{poll['id']}/vote", json=body).status_code == 422


@pytest.mark.parametrize("member", [False, True])
def test_feed_renders_results_mode_after_vote(client, db, poll, member):
    if member:
        client.post("/auth/register", data=USER)
    else:
        client.get("/")
    before = client.get("/").text
    assert "data-choice-id" in before and "option__bar" not in before

    vote(client, poll, 1)
    after = client.get("/").text

    assert "data-choice-id" not in after
    assert "poll--voted" in after and 'style="width: 100.0%"' in after
    assert "%100" in after and "✓" in after and "1 oy" in after


def test_other_visitors_still_see_buttons(client, poll):
    vote(client, poll)

    assert "data-choice-id" in TestClient(app).get("/").text
