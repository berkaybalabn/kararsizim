"""Bildirim sayfası ve okunmamış sayısı."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from supabase import Client

from app.dependencies import get_current_user, get_db, require_user
from app.routers.pages import redirect, render
from app.schemas import CurrentUser

router = APIRouter(include_in_schema=False)


@router.get("/bildirimler")
def notifications_page(
    request: Request,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/bildirimler")
    items = (
        db.table("notifications")
        .select("id, text, url, read_at, created_at")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .limit(30)
        .execute()
        .data
    )
    response = render(request, "notifications.html", user, items=items)
    # Sayfa üretildikten sonra okundu işaretlenir; bu açılışta yeniler vurgulu kalır.
    if any(item["read_at"] is None for item in items):
        db.table("notifications").update({"read_at": datetime.now(timezone.utc).isoformat()}).eq(
            "user_id", user.id
        ).is_("read_at", "null").execute()
    return response


@router.get("/api/notifications/count")
def unread_count(user: CurrentUser = Depends(require_user), db: Client = Depends(get_db)):
    rows = (
        db.table("notifications")
        .select("id")
        .eq("user_id", user.id)
        .is_("read_at", "null")
        .limit(100)
        .execute()
        .data
    )
    return {"unread": len(rows)}
