from datetime import datetime, timedelta, timezone

from app.ranks import rank_for
from tests.test_phase5 import USER


def _create(client, **extra):
    return client.post("/polls/create", data={"question": "Ek özellik?", "choices": ["a", "b"], **extra})


def test_rank_thresholds():
    assert [rank_for(n)["key"] for n in (0, 99, 100, 299, 300)] == ["acemi", "acemi", "kalfa", "kalfa", "asli"]
    assert rank_for(40)["remaining"] == 60
    assert rank_for(0, granted=True)["key"] == "asli"


def test_rank_shown_on_profile_and_cards(client, db):
    client.post("/auth/register", data=USER)
    _create(client)
    db.points[db.users[0]["id"]] = 120
    assert "Kalfa üye" in client.get(f"/u/{USER['username']}").text
    assert "rank--kalfa" in client.get("/").text


def test_category_duration_and_permalink(client, db):
    client.post("/auth/register", data=USER)
    _create(client, category="yemek", duration="24")
    poll = db.polls[-1]
    assert poll["category"] == "yemek" and poll["closes_at"]
    assert "Ek özellik?" in client.get("/?kategori=yemek").text
    assert "Ek özellik?" not in client.get("/?kategori=film").text
    page = client.get(f"/anket/{poll['id']}")
    assert 'property="og:title" content="Ek özellik?"' in page.text and USER["email"] not in page.text
    assert client.get("/anket/00000000-0000-0000-0000-000000000000").status_code == 404

    poll["closes_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    vote = client.post(f"/api/polls/{poll['id']}/vote", json={"choice_id": poll["choices"][0]["id"]})
    assert vote.status_code == 410
    assert "data-choice-id" not in client.get(f"/anket/{poll['id']}").text


def test_reaction_toggles_and_needs_login(client, db):
    poll = db.add_poll("x", "Tepki?", ["a", "b"])
    url = f"/api/polls/{poll['id']}/reaction"
    assert client.post(url, json={"emoji": "👍"}).status_code == 401
    client.post("/auth/register", data=USER)
    assert client.post(url, json={"emoji": "💣"}).status_code == 400
    assert client.post(url, json={"emoji": "👍"}).json()["counts"]["👍"] == 1
    assert client.post(url, json={"emoji": "😂"}).json()["mine"] == "😂"
    assert len(db.reactions) == 1
    assert client.post(url, json={"emoji": "😂"}).json()["mine"] is None


def test_only_admin_features_one_poll_on_top(client, db):
    first = db.add_poll("x", "Eski anket?", ["a", "b"])
    second = db.add_poll("x", "Yeni anket?", ["a", "b"])
    client.post("/auth/register", data=USER)
    assert client.post(f"/api/polls/{first['id']}/feature").status_code == 403
    db.users[0]["is_admin"] = True
    client.post(f"/api/polls/{second['id']}/feature")
    client.post(f"/api/polls/{first['id']}/feature")
    assert [p.get("is_featured") for p in db.polls] == [True, False]
    page = client.get("/").text
    assert page.index("Eski anket?") < page.index("Yeni anket?") and page.count("Eski anket?</h2>") == 1
