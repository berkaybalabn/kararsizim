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
        self.db, self.row, self.match, self.changes = db, None, None, None

    def insert(self, row):
        self.row = row
        return self

    def select(self, _columns):
        return self

    def eq(self, column, value):
        assert column in ("email", "username", "id", "is_columnist")
        self.match = (column, value)
        return self

    def limit(self, _count):
        return self

    def update(self, changes):
        self.changes = changes
        return self

    def order(self, _column):
        return self

    def execute(self):
        if self.changes is not None:
            column, value = self.match
            for user in self.db.users:
                if user[column] == value:
                    user.update(self.changes)
            return _Result([])
        if self.row is None and self.match is None:
            return _Result(sorted(self.db.users, key=lambda u: u["username"]))
        if self.row is None:
            column, value = self.match
            return _Result([dict(u) for u in self.db.users if u.get(column) == value])  # gerçek DB gibi kopya
        for column in ("email", "username"):
            if any(u[column] == self.row[column] for u in self.db.users):
                raise APIError(
                    {"code": "23505", "message": f'violates unique constraint "users_{column}_key"'}
                )
        user = {"id": str(uuid.uuid4()), **self.row}
        self.db.users.append(user)
        return _Result([user])


class _PollsQuery:
    def __init__(self, db):
        self.db, self.filters, self.deleting, self.changes = db, {}, False, None

    def select(self, _columns):
        return self

    def delete(self):
        self.deleting = True
        return self

    def update(self, changes):
        self.changes = changes
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def order(self, _column, desc=False):
        return self

    def limit(self, _count):
        return self

    def execute(self):
        def value(poll, column):
            if column == "author_id":
                return poll["author"]["id"]
            return poll.get(column, False if column == "is_featured" else None)

        rows = [p for p in self.db.polls if all(value(p, k) == v for k, v in self.filters.items())]
        if self.changes:
            for poll in rows:
                poll.update(self.changes)
        if self.deleting:
            for poll in rows:
                self.db.polls.remove(poll)
                self.db.votes = [v for v in self.db.votes if v["poll_id"] != poll["id"]]
        return _Result([{**p, "author_id": p["author"]["id"]} for p in rows])


class _ReactionsQuery:
    def __init__(self, db):
        self.db, self.filters, self.row, self.deleting = db, {}, None, False

    def select(self, _columns):
        return self

    def upsert(self, row, on_conflict):
        assert on_conflict == "poll_id,user_id"
        self.row = row
        return self

    def delete(self):
        self.deleting = True
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def limit(self, _count):
        return self

    def execute(self):
        if self.row:
            self.filters = {k: self.row[k] for k in ("poll_id", "user_id")}
        rows = [r for r in self.db.reactions if all(r[k] == v for k, v in self.filters.items())]
        if self.row or self.deleting:
            self.db.reactions = [r for r in self.db.reactions if r not in rows]
        if self.row:
            self.db.reactions.append(dict(self.row))
        return _Result(rows)


class _CommentsQuery:
    def __init__(self, db):
        self.db, self.row, self.filters, self.deleting = db, None, {}, False

    def insert(self, row):
        self.row = row
        return self

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def order(self, _column, desc=False):
        return self

    def delete(self):
        self.deleting = True
        return self

    def limit(self, _count):
        return self

    def execute(self):
        if self.row is not None:
            if any(all(c[k] == self.row[k] for k in ("poll_id", "user_id")) for c in self.db.comments):
                raise APIError({"code": "23505", "message": "x"})
            name = next((u["username"] for u in self.db.users if u["id"] == self.row["user_id"]), "?")
            self.db.comments.append({**self.row, "id": str(uuid.uuid4()), "created_at": "", "users": {"username": name}})
            return _Result([self.row])
        rows = [
            c for c in reversed(self.db.comments)
            if all(c[k] == v for k, v in self.filters.items())
        ]
        if self.deleting:
            self.db.comments = [c for c in self.db.comments if c not in rows]
        return _Result(rows)


class _ArticlesQuery:
    def __init__(self, db):
        self.db, self.row, self.id, self.deleting, self.author = db, None, None, False, None

    def insert(self, row):
        self.row = row
        return self

    def select(self, _columns):
        return self

    def delete(self):
        self.deleting = True
        return self

    def eq(self, column, value):
        if column == "author_id":
            self.author = value
        else:
            self.id = value
        return self

    def order(self, _column, desc=False):
        return self

    def limit(self, _count):
        return self

    def execute(self):
        if self.row is not None:
            name = next(u["username"] for u in self.db.users if u["id"] == self.row["author_id"])
            article = {**self.row, "id": str(uuid.uuid4()), "users": {"username": name},
                       "created_at": datetime.now(timezone.utc).isoformat()}
            self.db.articles.append(article)
            return _Result([article])
        rows = [dict(a) for a in self.db.articles if self.id in (None, a["id"]) and self.author in (None, a["author_id"])]
        if self.deleting:
            self.db.articles = [a for a in self.db.articles if a["id"] != self.id]
        return _Result(rows)


class _Storage:
    def __init__(self):
        self.files: dict[str, bytes] = {}

    def from_(self, _bucket):
        return self

    def upload(self, path, data, _options):
        self.files[path] = data

    def remove(self, paths):
        for path in paths:
            self.files.pop(path, None)


class _MessagesQuery:
    def __init__(self, db):
        self.db, self.row, self.id, self.deleting, self.count = db, None, None, False, None

    def insert(self, row):
        self.row = row
        return self

    def select(self, _columns):
        return self

    def delete(self):
        self.deleting = True
        return self

    def eq(self, _column, value):
        self.id = value
        return self

    def order(self, _column, desc=False):
        return self

    def limit(self, count):
        self.count = count
        return self

    def execute(self):
        if self.row is not None:
            user = next(u for u in self.db.users if u["id"] == self.row["user_id"])
            self.db.message_seq += 1
            self.db.messages.append({
                **self.row, "id": self.db.message_seq,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "users": {"username": user["username"], "avatar": user.get("avatar")},
            })
            return _Result([])
        rows = [m for m in reversed(self.db.messages) if self.id in (None, m["id"])]
        if self.deleting:
            self.db.messages = [m for m in self.db.messages if m not in rows]
        return _Result(rows[: self.count])


class _NotificationsQuery:
    def __init__(self, db):
        self.db, self.filters, self.rows, self.changes, self.once = db, {}, None, None, False

    def upsert(self, rows, on_conflict, ignore_duplicates):
        assert on_conflict == "user_id,ref"
        self.rows, self.once = rows, ignore_duplicates
        return self

    def update(self, changes):
        self.changes = changes
        return self

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def is_(self, column, _null):
        self.filters[column] = None
        return self

    def order(self, _column, desc=False):
        return self

    def limit(self, _count):
        return self

    def execute(self):
        if self.rows is not None:
            for row in self.rows:
                key = (row["user_id"], row["ref"])
                old = next((n for n in self.db.notifications if (n["user_id"], n["ref"]) == key), None)
                if old is None:
                    self.db.notifications.append({**row, "id": len(self.db.notifications) + 1})
                elif not self.once:
                    old.update(row)
            return _Result([])
        found = [n for n in self.db.notifications if all(n[k] == v for k, v in self.filters.items())]
        if self.changes:
            for item in found:
                item.update(self.changes)
        return _Result([dict(n) for n in reversed(found)])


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
        self.votes: list[dict] = []  # {poll_id, choice_id, user_id, guest_id}
        self.comments: list[dict] = []
        self.articles: list[dict] = []
        self.hits: dict[str, int] = {}
        self.messages: list[dict] = []
        self.message_seq = 0
        self.notifications: list[dict] = []
        self.reactions: list[dict] = []
        self.points: dict[str, int] = {}
        self.storage = _Storage()

    def table(self, name):
        if name == "notifications":
            return _NotificationsQuery(self)
        if name == "reactions":
            return _ReactionsQuery(self)
        if name == "messages":
            return _MessagesQuery(self)
        if name == "articles":
            return _ArticlesQuery(self)
        if name == "comments":
            return _CommentsQuery(self)
        if name == "polls":
            return _PollsQuery(self)
        assert name == "users"
        return _UsersQuery(self)

    def rpc(self, name, params):
        if name not in ("hit_rate_limit", "user_points", "get_feed_v2"):  # her istekte çağrılır; testler iş çağrılarını izler
            self.rpc_calls.append((name, params))
        handler = getattr(self, f"_rpc_{name}", None)  # merge_guest_votes: yalnızca kayıt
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
            "author": {"id": str(uuid.uuid4()), "username": username, "avatar": None},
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
        poll = self.add_poll(author["username"], params["p_question"], params["p_choices"])
        poll["author"]["id"] = author["id"]
        return poll["id"]

    def _rpc_get_feed(self, params):
        key = lambda p: (datetime.fromisoformat(p["created_at"]), p["id"])
        rows = sorted(self.polls, key=key, reverse=True)
        if params["p_before_created_at"]:
            cursor = (
                datetime.fromisoformat(params["p_before_created_at"]),
                params["p_before_id"],
            )
            rows = [p for p in rows if key(p) < cursor]
        user_id, guest_id = params["p_user_id"], params["p_guest_id"]
        feed = []
        for p in rows[: params["p_limit"]]:
            votes = self._votes_of(p["id"])
            if user_id:
                mine = seen = [v for v in votes if v["user_id"] == user_id]
            else:
                seen = [v for v in votes if guest_id and v["guest_id"] == guest_id]
                mine = [v for v in seen if v["user_id"] is None]
            feed.append({
                **self._results(p), "id": p["id"], "question": p["question"],
                "created_at": p["created_at"], "author": p["author"],
                "has_voted": bool(seen),
                "comment_count": sum(c["poll_id"] == p["id"] for c in self.comments),
                "my_choice_id": mine[0]["choice_id"] if mine else None,
            })
        return feed

    def _rpc_hit_rate_limit(self, params):
        self.hits[params["p_key"]] = self.hits.get(params["p_key"], 0) + 1
        return self.hits[params["p_key"]] <= params["p_max"]

    def _rpc_user_points(self, params):
        return {uid: self.points.get(uid, 0) for uid in params["p_ids"]}

    def _rpc_get_feed_v2(self, params):
        now = datetime.now(timezone.utc)
        everything = self._rpc_get_feed({**params, "p_limit": len(self.polls)})
        extras = {p["id"]: p for p in self.polls}
        feed = []
        for item in everything:
            poll = extras[item["id"]]
            closes = poll.get("closes_at")
            mine = [r for r in self.reactions if r["poll_id"] == item["id"]]
            item.update(
                category=poll.get("category"), closes_at=closes,
                is_closed=bool(closes) and datetime.fromisoformat(closes) <= now,
                is_featured=poll.get("is_featured", False),
                reactions={r["emoji"]: sum(x["emoji"] == r["emoji"] for x in mine) for r in mine},
                my_reaction=next((r["emoji"] for r in mine if r["user_id"] == params["p_user_id"]), None),
            )
            if params["p_category"] and item["category"] != params["p_category"]:
                continue
            if params["p_poll_id"] and item["id"] != params["p_poll_id"]:
                continue
            if params["p_featured"] and not item["is_featured"]:
                continue
            feed.append(item)
        return feed[: params["p_limit"]]

    def _votes_of(self, poll_id):
        return [v for v in self.votes if v["poll_id"] == poll_id]

    def _results(self, poll):
        """get_poll_results() taklidi."""
        counts = [v["choice_id"] for v in self._votes_of(poll["id"])]
        return {
            "poll_id": poll["id"],
            "total_votes": len(counts),
            "choices": [{**c, "votes": counts.count(c["id"])} for c in poll["choices"]],
        }

    def _rpc_cast_vote(self, params):
        def fail(code):
            raise APIError({"code": code, "message": "x"})

        poll = next((p for p in self.polls if p["id"] == params["p_poll_id"]), None)
        if poll is None:
            fail("P0002")
        if poll.get("closes_at") and datetime.fromisoformat(poll["closes_at"]) <= datetime.now(timezone.utc):
            fail("KZ001")
        if params["p_choice_id"] not in [c["id"] for c in poll["choices"]]:
            fail("22023")
        user_id, guest_id = params["p_user_id"], params["p_guest_id"]
        column, voter = ("user_id", user_id) if user_id else ("guest_id", guest_id)
        if any(v[column] == voter for v in self._votes_of(poll["id"])):
            fail("23505")
        self.votes.append({
            "poll_id": poll["id"], "choice_id": params["p_choice_id"],
            "user_id": user_id, "guest_id": guest_id,
        })
        return self._results(poll)


@pytest.fixture
def db():
    fake = FakeDB()
    app.dependency_overrides[get_db] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(db):
    return TestClient(app, follow_redirects=False)
