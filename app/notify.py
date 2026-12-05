"""Seçici bildirimler. Yalnızca dört olay bildirim üretir:

* Anketine yorum geldi (anket başına tek satır, yeni yorumda tazelenir)
* Anketin 5 / 10 / 25 / 50 / 100 / 250 / 500 oya ulaştı
* Yeni köşe yazısı (kişi başına tek satır; birikmez)
* Asli üye oldun

Bildirim hatası asıl işlemi (yorum, oy, yazı) asla bozmaz.
"""

import functools
import logging
from datetime import datetime, timezone

from supabase import Client

logger = logging.getLogger(__name__)

VOTE_MILESTONES = {5, 10, 25, 50, 100, 250, 500}


def _quiet(function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            function(*args, **kwargs)
        except Exception:
            logger.exception("Bildirim oluşturulamadı")

    return wrapper


def _short(text: str, length: int = 80) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


def _put(db: Client, user_ids: list[str], ref: str, text: str, url: str, once: bool = False) -> None:
    if not user_ids:
        return
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {"user_id": uid, "ref": ref, "text": text, "url": url, "read_at": None, "created_at": now}
        for uid in user_ids
    ]
    db.table("notifications").upsert(rows, on_conflict="user_id,ref", ignore_duplicates=once).execute()


def _poll(db: Client, poll_id: str) -> dict | None:
    rows = db.table("polls").select("author_id, question").eq("id", poll_id).limit(1).execute().data
    return rows[0] if rows else None


@_quiet
def poll_commented(db: Client, poll_id: str, commenter_id: str, commenter: str) -> None:
    poll = _poll(db, poll_id)
    if poll and poll["author_id"] != commenter_id:
        _put(
            db, [poll["author_id"]], f"comment:{poll_id}",
            f"@{commenter} anketine yorum yaptı: {_short(poll['question'])}", f"/#anket-{poll_id}",
        )


@_quiet
def votes_reached(db: Client, poll_id: str, total: int) -> None:
    if total not in VOTE_MILESTONES:
        return
    poll = _poll(db, poll_id)
    if poll:
        _put(
            db, [poll["author_id"]], f"votes:{poll_id}:{total}",
            f"Anketin {total} oya ulaştı: {_short(poll['question'])}", f"/#anket-{poll_id}", once=True,
        )


@_quiet
def article_published(db: Client, article_id: str, title: str, author_id: str, author: str) -> None:
    members = db.table("users").select("id").order("username").limit(1000).execute().data
    _put(
        db, [m["id"] for m in members if m["id"] != author_id], "article",
        f"Yeni köşe yazısı, @{author}: {_short(title)}", f"/yazilar/{article_id}",
    )


@_quiet
def became_columnist(db: Client, user_id: str) -> None:
    _put(db, [user_id], "columnist", "Artık asli üyesin; köşe yazısı yazabilirsin.", "/yazilar", once=True)
