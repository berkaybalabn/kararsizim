import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

USER = {"email": "ayse@example.com", "username": "ayse_1", "password": "gizli-parola"}


@pytest.fixture
def member(client):
    client.post("/auth/register", data=USER)
    return client


def create(client, db, question="Silinecek anket?"):
    db.hits.clear()  # istek sınırı bu testlerin konusu değil
    client.post("/polls/create", data={"question": question, "choices": ["A", "B"]})
    return db.polls[-1]


def test_owner_deletes_poll_with_votes(member, db):
    poll = create(member, db)
    member.post(f"/api/polls/{poll['id']}/vote", json={"choice_id": poll["choices"][0]["id"]})

    response = member.delete(f"/api/polls/{poll['id']}")

    assert response.status_code == 204
    assert db.polls == [] and db.votes == []


def test_guest_cannot_delete(client, db):
    poll = db.add_poll("veli", "Başkasının anketi?", ["A", "B"])

    assert client.delete(f"/api/polls/{poll['id']}").status_code == 401
    assert db.polls == [poll]


def test_other_member_cannot_delete(member, db):
    poll = db.add_poll("veli", "Başkasının anketi?", ["A", "B"])

    assert member.delete(f"/api/polls/{poll['id']}").status_code == 403
    assert db.polls == [poll]


def test_delete_unknown_poll_is_404(member):
    assert member.delete(f"/api/polls/{uuid.uuid4()}").status_code == 404


def test_delete_button_only_on_own_cards_including_load_more(member, db):
    for i in range(21):
        create(member, db, f"Benim anketim {i}?")
    db.add_poll("veli", "Başkasının anketi?", ["A", "B"])

    first = member.get("/").text
    more = re.search(r'data-load-more="([^"]+)"', first).group(1).replace("&amp;", "&")

    assert first.count("data-delete-poll") == 19  # 20 kartın biri başkasının
    assert member.get(more).text.count("data-delete-poll") == 2
    assert "data-delete-poll" not in TestClient(app).get("/").text


@pytest.mark.parametrize("origin", ["https://evil.example", "null"])
def test_cross_origin_writes_are_rejected(member, db, origin):
    response = member.post(
        "/polls/create",
        data={"question": "Dış siteden?", "choices": ["A", "B"]},
        headers={"Origin": origin},
    )

    assert response.status_code == 403
    assert db.polls == []


def test_same_origin_write_is_allowed(client):
    response = client.post("/auth/logout", headers={"Origin": "http://testserver"})

    assert response.status_code == 303


def test_security_headers(client):
    headers = client.get("/").headers

    assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"


def test_static_files_are_versioned_and_served(client):
    page = client.get("/").text
    urls = re.findall(r'(?:href|src)="(/static/[^"]+)"', page)

    assert len(urls) >= 3
    for url in urls:
        assert "?v=" in url
        assert client.get(url).status_code == 200


def test_unknown_page_is_friendly_but_api_stays_json(client):
    page = client.get("/yok")

    assert page.status_code == 404 and "Aradığın sayfa bulunamadı." in page.text
    assert client.get("/api/yok").json() == {"detail": "Not Found"}
