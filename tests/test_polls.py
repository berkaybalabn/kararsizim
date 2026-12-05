import re
from datetime import datetime, timedelta, timezone
from html import unescape

import pytest

from app.timefmt import time_ago

USER = {"email": "ayse@example.com", "username": "ayse_1", "password": "gizli-parola"}


@pytest.fixture
def member(client):
    client.post("/auth/register", data=USER)
    return client


def create(client, question="Sinema mı restoran mı?", choices=("Sinema", "Restoran")):
    return client.post("/polls/create", data={"question": question, "choices": list(choices)})


def create_calls(db):
    return [params for name, params in db.rpc_calls if name == "create_poll"]


def test_guest_cannot_create_poll(client, db):
    response = create(client)

    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/create"
    assert create_calls(db) == []


def test_member_creates_poll_and_sees_it_in_feed(member, db):
    response = create(member)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    page = member.get("/").text
    assert "Sinema mı restoran mı?" in page and "Restoran" in page
    assert 'href="/u/ayse_1"' in page and "@ayse_1" in page
    assert USER["email"] not in page


def test_input_is_cleaned_and_blank_choices_dropped(member, db):
    create(member, "  Hangi\r\n tasarım\x00 daha iyi?  ", ["  A ", "", "   ", "B"])

    (params,) = create_calls(db)
    assert params["p_question"] == "Hangi tasarım daha iyi?"
    assert params["p_choices"] == ["A", "B"]
    assert params["p_author_id"] == db.users[0]["id"]


@pytest.mark.parametrize("count", [2, 5])
def test_choice_count_limits_accepted(member, db, count):
    assert create(member, choices=[f"Seçenek {i}" for i in range(count)]).status_code == 303


@pytest.mark.parametrize(
    "question, choices, message",
    [
        ("Ne?", ["A", "B"], "Soru 5 ile 280"),
        ("    a    ", ["A", "B"], "Soru 5 ile 280"),
        ("x" * 281, ["A", "B"], "Soru 5 ile 280"),
        ("Geçerli soru?", [], "En az 2, en fazla 5"),
        ("Geçerli soru?", ["A", "  "], "En az 2, en fazla 5"),
        ("Geçerli soru?", list("ABCDEF"), "En az 2, en fazla 5"),
        ("Geçerli soru?", ["A", "x" * 101], "en fazla 100 karakter"),
    ],
)
def test_create_validation(member, db, question, choices, message):
    response = create(member, question, choices)

    assert response.status_code == 400
    assert message in response.text
    assert create_calls(db) == []


def test_failed_form_keeps_values(member):
    response = create(member, "Ne?", ["Birinci", "İkinci", "Üçüncü"])

    for value in ("Ne?", "Birinci", "İkinci", "Üçüncü"):
        assert value in response.text


def test_user_content_is_escaped(member):
    create(member, "<script>alert(1)</script>", ['"><img src=x>', "B"])

    page = member.get("/").text
    assert "<script>alert(1)</script>" not in page
    assert "<img src=x>" not in page


def test_empty_state(client):
    assert "Burası henüz sessiz" in client.get("/").text


def test_feed_pagination_newest_first_without_gaps(client, db):
    for i in range(45):
        db.add_poll("ayse_1", f"Soru {i:02d}?", ["A", "B"])

    pages, url = [], "/"
    while url:
        text = client.get(url).text
        pages.append(re.findall(r">(Soru \d\d\?)</h2>", text))
        match = re.search(r'data-load-more="([^"]+)"', text)
        url = unescape(match.group(1)) if match else None

    assert [len(page) for page in pages] == [20, 20, 5]
    assert sum(pages, []) == [f"Soru {i:02d}?" for i in reversed(range(45))]


def test_exactly_one_page_has_no_load_more(client, db):
    for i in range(20):
        db.add_poll("ayse_1", f"Soru {i:02d}?", ["A", "B"])

    assert "data-load-more" not in client.get("/").text


def test_feed_rejects_bad_cursor(client):
    assert client.get("/feed?before=x&before_id=y").status_code == 422


@pytest.mark.parametrize(
    "delta, expected",
    [
        (timedelta(seconds=-5), "az önce"),
        (timedelta(seconds=59), "az önce"),
        (timedelta(minutes=3), "3 dk önce"),
        (timedelta(hours=5), "5 sa önce"),
        (timedelta(days=2), "2 gün önce"),
        (timedelta(days=45), "12 Eki 2026"),
    ],
)
def test_time_ago(delta, expected):
    now = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)

    assert time_ago((now - delta).isoformat(), now) == expected
