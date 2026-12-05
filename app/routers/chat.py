"""Genel sohbet: yalnızca üyeler. İstemci birkaç saniyede bir son mesajları ister."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from supabase import Client

from app import ratelimit
from app.avatars import avatar_url
from app.dependencies import get_current_user, get_db, require_user
from app.routers.pages import redirect, render
from app.schemas import CurrentUser
from app.timefmt import time_ago

router = APIRouter(include_in_schema=False)

MESSAGE_MAX = 300
PAGE = 50


class MessageIn(BaseModel):
    body: str


@router.get("/sohbet")
def chat_page(request: Request, user: CurrentUser | None = Depends(get_current_user)):
    if user is None:
        return redirect("/login?next=/sohbet")
    return render(request, "chat.html", user)


@router.get("/api/chat")
def list_messages(user: CurrentUser = Depends(require_user), db: Client = Depends(get_db)):
    """Son mesajlar, eskiden yeniye. Silinenler de böylece diğer ekranlardan kalkar."""
    rows = (
        db.table("messages")
        .select("id, user_id, body, created_at, users(username, avatar)")
        .order("id", desc=True)
        .limit(PAGE)
        .execute()
        .data
    )
    return {
        "messages": [
            {
                "id": row["id"],
                "username": row["users"]["username"],
                "avatar_url": avatar_url(row["users"].get("avatar")),
                "body": row["body"],
                "time": time_ago(row["created_at"]),
                "mine": row["user_id"] == user.id,
                "can_delete": user.is_admin or row["user_id"] == user.id,
            }
            for row in reversed(rows)
        ]
    }


@router.post("/api/chat", status_code=status.HTTP_201_CREATED)
def send_message(
    payload: MessageIn,
    user: CurrentUser = Depends(require_user),
    db: Client = Depends(get_db),
):
    body = " ".join(payload.body.replace("\x00", "").split())
    if not 1 <= len(body) <= MESSAGE_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mesaj 1 ile 300 karakter arasında olmalı.")
    ratelimit.enforce(db, "chat", user.id)
    db.table("messages").insert({"user_id": user.id, "body": body}).execute()
    return {"status": "success"}


@router.delete("/api/chat/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(
    message_id: int,
    user: CurrentUser = Depends(require_user),
    db: Client = Depends(get_db),
):
    rows = db.table("messages").select("user_id").eq("id", message_id).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mesaj bulunamadı.")
    if rows[0]["user_id"] != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca kendi mesajını silebilirsin.")
    db.table("messages").delete().eq("id", message_id).execute()
