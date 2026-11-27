import os
import uuid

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
    def execute(self):
        return _Result(0)


class FakeDB:
    """Auth akışlarının kullandığı supabase-py yüzeyinin bellek içi taklidi."""

    def __init__(self):
        self.users: list[dict] = []
        self.rpc_calls: list[tuple[str, dict]] = []

    def table(self, name):
        assert name == "users"
        return _UsersQuery(self)

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        return _Rpc()


@pytest.fixture
def db():
    fake = FakeDB()
    app.dependency_overrides[get_db] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(db):
    return TestClient(app, follow_redirects=False)
