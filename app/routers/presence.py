"""Üyeler paneli: kim çevrimiçi, kim değil. Herkes görür."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from supabase import Client

from app.avatars import avatar_url
from app.dependencies import get_current_user, get_db
from app.schemas import CurrentUser

router = APIRouter(include_in_schema=False)

# İstemci dakikada bir yoklar; bir yoklama kaçsa da üye çevrimiçi kalır.
ONLINE_WINDOW = timedelta(minutes=2, seconds=30)
LIMIT = 500


@router.get("/api/members")
def members(user: CurrentUser | None = Depends(get_current_user), db: Client = Depends(get_db)):
    """İsteği yapan üyeyse "görüldü" işaretlenir. Son görülme zamanı istemciye gönderilmez."""
    now = datetime.now(timezone.utc)
    if user:
        db.table("users").update({"last_seen_at": now.isoformat()}).eq("id", user.id).execute()
    rows = (
        db.table("users")
        .select("username, avatar, last_seen_at, is_banned")
        .order("username")
        .limit(LIMIT)
        .execute()
        .data
    )
    online, offline = [], []
    for row in rows:
        if row.get("is_banned"):
            continue
        seen = row.get("last_seen_at")
        active = bool(seen) and now - datetime.fromisoformat(seen) <= ONLINE_WINDOW
        (online if active else offline).append(
            {"username": row["username"], "avatar_url": avatar_url(row.get("avatar"))}
        )
    return {"online": online, "offline": offline}
