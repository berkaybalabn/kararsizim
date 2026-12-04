import pytest

from app import security

USER = {"email": "ayse@example.com", "username": "ayse_1", "password": "gizli-parola"}


def register(client, **overrides):
    return client.post("/auth/register", data={**USER, **overrides})


def test_register_creates_user_sets_cookie_and_redirects(client, db):
    response = register(client, email="  Ayse@Example.COM ")

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"].lower()
    assert "access_token=" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie and "max-age=604800" in cookie
    assert "secure" not in cookie  # yalnızca production'da
    assert db.users[0]["email"] == "ayse@example.com"
    assert db.users[0]["password_hash"] != USER["password"]
    assert security.verify_password(USER["password"], db.users[0]["password_hash"])


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"email": "gecersiz"}, "Geçerli bir e-posta adresi girin."),
        ({"username": "Ay"}, "Kullanıcı adı 3-24 karakter"),
        ({"username": "ayse_1\n"}, "Kullanıcı adı 3-24 karakter"),
        ({"password": "12345"}, "Parola en az 6 karakter olmalı."),
        ({"password": "ş" * 37}, "Parola çok uzun"),
    ],
)
def test_register_validation(client, db, overrides, message):
    response = register(client, **overrides)

    assert response.status_code == 400
    assert message in response.text
    assert db.users == []


def test_register_empty_form_shows_html_errors(client, db):
    response = client.post("/auth/register", data={})

    assert response.status_code == 400
    assert "text/html" in response.headers["content-type"]


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"username": "baska"}, "Bu e-posta adresiyle zaten bir hesap var."),
        ({"email": "baska@example.com"}, "Bu kullanıcı adı alınmış."),
    ],
)
def test_register_duplicates(client, overrides, message):
    register(client)
    client.cookies.clear()

    response = register(client, **overrides)

    assert response.status_code == 409
    assert message in response.text


def test_login_logout_flow(client):
    register(client)
    client.cookies.clear()

    response = client.post(
        "/auth/login",
        data={"identifier": "AYSE@example.com", "password": USER["password"], "next": "/create"},
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/create"
    assert client.get("/create").status_code == 200
    assert "@ayse_1" in client.get("/").text

    response = client.post("/auth/logout")
    assert response.status_code == 303
    assert "@ayse_1" not in client.get("/").text
    assert client.get("/create").status_code == 303


@pytest.mark.parametrize("email", [USER["email"], "yok@example.com"])
def test_login_failure_is_generic(client, email):
    register(client)
    client.cookies.clear()

    response = client.post("/auth/login", data={"identifier": email, "password": "yanlis-parola"})

    assert response.status_code == 401
    assert "E-posta/kullanıcı adı veya parola hatalı." in response.text
    assert "access_token" not in response.headers.get("set-cookie", "")


@pytest.mark.parametrize(
    "target", ["https://evil.example", "//evil.example", "/\\evil.example", "/\t/evil.example", "x"]
)
def test_login_blocks_open_redirect(client, target):
    register(client)
    client.cookies.clear()

    response = client.post(
        "/auth/login",
        data={"identifier": USER["email"], "password": USER["password"], "next": target},
    )

    assert response.headers["location"] == "/"


def test_guest_create_redirects_to_login(client):
    response = client.get("/create")

    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/create"
    assert 'name="next" value="/create"' in client.get("/login?next=/create").text


def test_logged_in_user_skips_register_page(client):
    register(client)

    response = client.get("/register")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_tampered_token_is_ignored(client):
    client.cookies.set("access_token", "sahte.token.degeri")

    assert client.get("/create").status_code == 303


def test_email_never_sent_to_client(client):
    responses = [
        register(client),
        client.get("/"),
        client.get("/create"),
    ]
    responses.append(register(client, username="baska"))  # kopya e-posta hatası
    client.cookies.clear()
    responses.append(register(client, password="1"))  # doğrulama hatası
    responses.append(
        client.post("/auth/login", data={"identifier": USER["email"], "password": "yanlis"})
    )

    for response in responses:
        assert USER["email"] not in response.text.lower()
        assert USER["email"] not in str(response.headers).lower()
    token = responses[0].cookies["access_token"]
    assert "email" not in security.decode_access_token(token)


def test_guest_votes_merged_on_sign_in(client, db):
    guest_id = security.new_guest_id()
    client.cookies.set("guest_id", security.sign_guest_id(guest_id))

    register(client)

    assert db.rpc_calls == [
        ("merge_guest_votes", {"p_user_id": db.users[0]["id"], "p_guest_id": guest_id})
    ]


def test_unsigned_guest_cookie_is_rejected(client, db):
    client.cookies.set("guest_id", f"{security.new_guest_id()}.sahte")

    register(client)

    assert db.rpc_calls == []


def test_unconfigured_database_shows_friendly_error():
    from fastapi.testclient import TestClient

    from app.database import get_supabase
    from app.main import app

    get_supabase.cache_clear()
    response = TestClient(app).post("/auth/login", data={"identifier": "a@example.com", "password": "x"})

    assert response.status_code == 503
    assert "SUPABASE" not in response.text


@pytest.mark.parametrize("identifier", [USER["username"], f"  @{USER['username'].upper()} "])
def test_login_with_username(client, identifier):
    register(client)
    client.cookies.clear()

    response = client.post(
        "/auth/login", data={"identifier": identifier, "password": USER["password"]}
    )

    assert response.status_code == 303
    assert "access_token" in response.cookies
