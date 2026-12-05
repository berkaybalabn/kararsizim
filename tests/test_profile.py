from io import BytesIO

from PIL import Image

from tests.test_phase5 import USER


def _png():
    output = BytesIO()
    Image.new("RGB", (800, 400), "red").save(output, "PNG")
    return output.getvalue()


def test_preset_then_photo_then_admin_reset(client, db):
    client.post("/auth/register", data=USER)
    assert client.post("/hesap/profil", data={"bio": "  <i>selam</i> ", "preset": "3"}).status_code == 303
    assert db.users[0]["avatar"] == "preset:3"
    assert "avatars/3.svg" in client.get("/").text

    client.post("/hesap/profil", data={"bio": "x", "preset": "3"}, files={"photo": ("a.png", _png(), "image/png")})
    [(path, data)] = db.storage.files.items()
    assert db.users[0]["avatar"] == f"photo:{path}"
    assert Image.open(BytesIO(data)).size == (256, 256)

    db.users[0]["is_admin"] = True
    client.post(f"/admin/users/{db.users[0]['id']}", data={"action": "avatar_reset"})
    assert db.users[0]["avatar"] is None and db.storage.files == {}


def test_public_profile_escapes_and_hides_email(client, db):
    client.post("/auth/register", data=USER)
    client.post("/hesap/profil", data={"bio": "<i>selam</i>"})
    client.post("/polls/create", data={"question": "Profilde görünür mü?", "choices": ["a", "b"]})
    client.cookies.clear()
    page = client.get(f"/u/{USER['username']}")
    assert page.status_code == 200 and "Profilde görünür mü?" in page.text
    assert "&lt;i&gt;selam" in page.text and USER["email"] not in page.text
    assert client.get("/u/yokboyle").status_code == 404


def test_bio_limit_and_guest_blocked(client, db):
    assert client.post("/hesap/profil", data={"bio": "x"}).status_code == 303
    client.post("/auth/register", data=USER)
    assert client.post("/hesap/profil", data={"bio": "x" * 161}).status_code == 400
