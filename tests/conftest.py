import os
import uuid
from datetime import datetime, timedelta, timezone

# Testler gerçek .env değerlerine bağlı olmasın (ortam değişkenleri .env'i ezer).
os.environ["JWT_SECRET_KEY"] = "test-secret-key-only-for-pytest-0123456789"
os.environ["ENVIRONMENT"] = "development"
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.dependencies import get_db
from app.main import app


class _Result:
    def __init__(self, data):
        self.data = data


class _UsersQuery:
    def __init__(self, db):
        self.db, self.row, self.email = db, None, None

    def insert(self, row):
        self.row = row
        return self

    def select(self, _columns):
        return self

    def eq(self, column, value):
        assert column == "email"
        self.email = value
        return self

    def limit(self, _count):
        return self

    def execute(self):
        if self.row is None:
            return _Result([u for u in self.db.users if u["email"] == self.email])
        for column in ("email", "username"):
            if any(u[column] == self.row[column] for u in self.db.users):
                raise APIError(
                    {"code": "23505", "message": f'violates unique constraint "users_{column}_key"'}
                )
        user = {"id": str(uuid.uuid4()), **self.row}
        self.db.users.append(user)
        return _Result([user])


class _Rpc:
    def __init__(self, data):
        self.data = data

    def execute(self):
        return _Result(self.data)


class FakeDB:
    """Auth akışlarının kullandığı supabase-py yüzeyinin bellek içi taklidi."""

    def __init__(self):
        self.users: list[dict] = []
        self.rpc_calls: list[tuple[str, dict]] = []
        self.polls: list[dict] = []

    def table(self, name):
        assert name == "users"
        return _UsersQuery(self)

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        handler = getattr(self, f"_rpc_{name}", None)
        return _Rpc(handler(params) if handler else 0)

    def add_poll(self, username, question, choices, created_at=None):
        # Varsayılan zaman damgaları artan sırada: sonradan eklenen daha yeni.
        created_at = created_at or (
            datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=len(self.polls))
        )
        poll = {
            "id": str(uuid.uuid4()),
            "question": question,
            "created_at": created_at.isoformat(),
            "author": {"id": str(uuid.uuid4()), "username": username},
            "my_choice_id": None,
            "total_votes": 0,
            "choices": [
                {"id": str(uuid.uuid4()), "text": text, "position": i, "votes": 0}
                for i, text in enumerate(choices)
            ],
        }
        self.polls.append(poll)
        return poll

    def _rpc_create_poll(self, params):
        author = next(u for u in self.users if u["id"] == params["p_author_id"])
        return self.add_poll(author["username"], params["p_question"], params["p_choices"])["id"]

    def _rpc_get_feed(self, params):
        key = lambda p: (datetime.fromisoformat(p["created_at"]), p["id"])
        rows = sorted(self.polls, key=key, reverse=True)
        if params["p_before_created_at"]:
            cursor = (
                datetime.fromisoformat(params["p_before_created_at"]),
                params["p_before_id"],
            )
            rows = [p for p in rows if key(p) < cursor]
        return rows[: params["p_limit"]]


@pytest.fixture
def db():
    fake = FakeDB()
    app.dependency_overrides[get_db] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(db):
    return TestClient(app, follow_redirects=False)
