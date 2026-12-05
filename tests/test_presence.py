from datetime import datetime, timedelta, timezone


def register(client, name):
    client.post("/auth/register", data={"email": f"{name}@example.com", "username": name, "password": "secret123"})


def test_guest_sees_members_without_being_marked_online(client, db):
    register(client, "uye")
    client.cookies.clear()

    data = client.get("/api/members").json()

    assert data["online"] == [] and [m["username"] for m in data["offline"]] == ["uye"]
    assert "last_seen_at" not in db.users[0]
    assert "members.js" in client.get("/").text


def test_members_split_and_hide_private_fields(client, db):
    register(client, "eski")
    register(client, "banli")
    register(client, "ben")
    old = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    db.users[0]["last_seen_at"] = old
    db.users[1]["is_banned"] = True

    response = client.get("/api/members")

    data = response.json()
    assert [m["username"] for m in data["online"]] == ["ben"]
    assert [m["username"] for m in data["offline"]] == ["eski"]
    assert "@example.com" not in response.text and "last_seen" not in response.text
    assert "members.js" in client.get("/").text


def test_panel_does_not_reuse_list_class(client):
    # ".members" profil/yönetim listelerinin sınıfı; panel onu kullanırsa listeler üst üste biner.
    assert 'class="members' not in client.get("/").text
