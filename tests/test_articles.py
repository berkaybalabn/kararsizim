from io import BytesIO

from PIL import Image

from tests.test_phase5 import USER

FORM = {"title": "İlk köşe yazım", "body": "Merhaba <script>\r\n" + "a" * 220}


def _member(client, db, columnist=True):
    client.post("/auth/register", data=USER)
    db.users[0]["is_columnist"] = columnist


def _png():
    output = BytesIO()
    Image.new("RGBA", (2400, 1200), (10, 20, 30, 128)).save(output, "PNG")
    return output.getvalue()


def test_every_member_can_write_with_daily_limit(client, db):
    assert client.post("/yazilar", data=FORM).status_code == 303  # misafir → giriş
    assert db.articles == []
    _member(client, db, columnist=False)
    assert "+ Yazı Yaz" in client.get("/yazilar").text
    assert client.get("/yazilar/yeni").status_code == 200
    codes = [client.post("/yazilar", data=FORM).status_code for _ in range(4)]
    assert codes == [303, 303, 303, 400] and len(db.articles) == 3
    assert db.notifications == []  # acemi yazısı bildirim üretmez


def test_columnist_publishes_with_image_and_deletes(client, db):
    _member(client, db)
    assert "+ Yazı Yaz" in client.get("/yazilar").text
    response = client.post("/yazilar", data=FORM, files={"image": ("a.png", _png(), "image/png")})
    assert response.status_code == 303
    [(path, data)] = db.storage.files.items()
    stored = Image.open(BytesIO(data))
    assert stored.format == "JPEG" and stored.size == (1600, 800)

    page = client.get(response.headers["location"]).text
    assert "&lt;script&gt;\n" in page and path in page and USER["email"] not in page

    assert client.post(response.headers["location"] + "/sil").status_code == 303
    assert db.articles == [] and db.storage.files == {}


def test_rejects_short_body_and_fake_image(client, db):
    _member(client, db)
    assert client.post("/yazilar", data={**FORM, "body": "kısa"}).status_code == 400
    bad = client.post("/yazilar", data=FORM, files={"image": ("a.jpg", b"<svg/>", "image/jpeg")})
    assert bad.status_code == 400 and "Görsel okunamadı" in bad.text
    assert db.articles == [] and db.storage.files == {}


def test_publish_without_image(client, db):
    _member(client, db)
    response = client.post("/yazilar", data=FORM, files={"image": ("", b"", "application/octet-stream")})
    assert response.status_code == 303 and db.articles[0]["image_path"] is None
