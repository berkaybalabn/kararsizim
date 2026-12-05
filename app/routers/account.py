"""Hesap sayfası (parola değiştirme) ve admin paneli."""

from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from supabase import Client

from app import ratelimit, security
from app.dependencies import get_current_user, get_db
from app.routers.pages import redirect, render
from app.schemas import MIN_PASSWORD_LENGTH, CurrentUser

router = APIRouter(include_in_schema=False)

# panel eylemi -> değişecek alan
_ACTIONS = {
    "columnist_on": {"is_columnist": True},
    "columnist_off": {"is_columnist": False},
    "ban": {"is_banned": True},
    "unban": {"is_banned": False},
}


@router.get("/hesap")
def account_page(
    request: Request, ok: bool = False, user: CurrentUser | None = Depends(get_current_user)
):
    if user is None:
        return redirect("/login?next=/hesap")
    return render(request, "account.html", user, changed=ok)


@router.post("/hesap/parola")
def change_password(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/hesap")

    def failed(message: str, code: int = status.HTTP_400_BAD_REQUEST):
        return render(request, "account.html", user, status_code=code, errors=[message])

    if not ratelimit.allowed(db, "password", user.id):
        return failed(ratelimit.TOO_MANY, status.HTTP_429_TOO_MANY_REQUESTS)
    row = db.table("users").select("password_hash").eq("id", user.id).limit(1).execute().data[0]
    if not security.verify_password(current_password, row["password_hash"]):
        return failed("Mevcut parola hatalı.")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return failed("Parola en az 6 karakter olmalı.")
    if len(new_password.encode()) > security.MAX_PASSWORD_BYTES:
        return failed("Parola çok uzun (en fazla 72 bayt).")

    version = user.session_version + 1
    db.table("users").update(
        {"password_hash": security.hash_password(new_password), "session_version": version}
    ).eq("id", user.id).execute()
    response = redirect("/hesap?ok=1")
    security.set_auth_cookie(
        response, security.create_access_token(user.id, user.username, version)
    )
    return response


def _require_admin(user: CurrentUser | None) -> CurrentUser:
    if user is None or not user.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND)  # panelin varlığı belli edilmez
    return user


@router.get("/admin")
def admin_page(
    request: Request,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    _require_admin(user)
    # E-posta bilinçli olarak seçilmez (admin dahil kimseye gönderilmez).
    users = (
        db.table("users")
        .select("id, username, is_admin, is_columnist, is_banned")
        .order("username")
        .limit(500)
        .execute()
        .data
    )
    return render(request, "admin.html", user, users=users)


@router.post("/admin/users/{user_id}")
def admin_update_user(
    user_id: UUID,
    action: str = Form(""),
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    _require_admin(user)
    if action not in _ACTIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Geçersiz işlem.")
    rows = db.table("users").select("is_admin").eq("id", str(user_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if action == "ban" and rows[0].get("is_admin"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Admin hesabı engellenemez.")
    db.table("users").update(_ACTIONS[action]).eq("id", str(user_id)).execute()
    return redirect("/admin")
