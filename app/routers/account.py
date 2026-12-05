"""Hesap, profil ve admin paneli."""

import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from supabase import Client

from app import notify, ratelimit, security
from app.avatars import BUCKET, PRESET_COUNT
from app.dependencies import get_current_user, get_db
from app.images import MAX_UPLOAD_BYTES, ImageError, to_jpeg
from app.ranks import ranks_for_users
from app.routers.pages import redirect, render
from app.schemas import MIN_PASSWORD_LENGTH, CurrentUser

router = APIRouter(include_in_schema=False)
logger = logging.getLogger(__name__)
BIO_MAX = 160

# panel eylemi -> değişecek alan
_ACTIONS = {
    "columnist_on": {"is_columnist": True},
    "columnist_off": {"is_columnist": False},
    "ban": {"is_banned": True},
    "unban": {"is_banned": False},
    "avatar_reset": {"avatar": None, "bio": ""},
}


def _profile(db: Client, column: str, value: str) -> dict | None:
    rows = db.table("users").select("id, username, avatar, bio, is_columnist, is_banned").eq(column, value).limit(1).execute().data
    return rows[0] if rows else None


def _account(request: Request, db: Client, user: CurrentUser, code: int = status.HTTP_200_OK, **context):
    return render(
        request, "account.html", user, status_code=code,
        profile=_profile(db, "id", user.id), preset_count=PRESET_COUNT,
        rank=ranks_for_users(db, [user.id])[user.id], **context,
    )


def _remove_photo(db: Client, avatar: str | None) -> None:
    if avatar and avatar.startswith("photo:"):
        try:
            db.storage.from_(BUCKET).remove([avatar.removeprefix("photo:")])
        except Exception:
            logger.exception("Eski profil fotoğrafı silinemedi")


@router.get("/hesap")
def account_page(
    request: Request,
    ok: str = "",
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/hesap")
    message = {"parola": "Parolan değiştirildi.", "profil": "Profilin güncellendi."}.get(ok)
    return _account(request, db, user, message=message)


@router.post("/hesap/profil")
def update_profile(
    request: Request,
    bio: str = Form(""),
    preset: str = Form(""),
    photo: UploadFile | None = File(None),
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/hesap")

    def failed(message: str, code: int = status.HTTP_400_BAD_REQUEST):
        return _account(request, db, user, code, errors=[message])

    if not ratelimit.allowed(db, "profile", user.id):
        return failed(ratelimit.TOO_MANY, status.HTTP_429_TOO_MANY_REQUESTS)
    bio = " ".join(bio.replace("\x00", "").split())
    if len(bio) > BIO_MAX:
        return failed("Tanıtım en fazla 160 karakter olabilir.")
    changes = {"bio": bio}
    raw = photo.file.read(MAX_UPLOAD_BYTES + 1) if photo else b""
    if raw:  # fotoğraf seçildiyse hazır avatar seçimine üstün gelir
        try:
            picture = to_jpeg(raw, square=256)
        except ImageError as error:
            return failed(str(error))
        path = f"{uuid4().hex}.jpg"
        db.storage.from_(BUCKET).upload(path, picture, {"content-type": "image/jpeg"})
        changes["avatar"] = f"photo:{path}"
    elif preset.isdigit() and 1 <= int(preset) <= PRESET_COUNT:
        changes["avatar"] = f"preset:{preset}"
    db.table("users").update(changes).eq("id", user.id).execute()
    if "avatar" in changes:
        _remove_photo(db, user.avatar)
    return redirect("/hesap?ok=profil")


@router.get("/u/{username}")
def profile_page(
    request: Request,
    username: str,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    profile = _profile(db, "username", username)
    if profile is None or profile.get("is_banned"):
        raise HTTPException(status.HTTP_404_NOT_FOUND)

    def latest(table: str, columns: str) -> list[dict]:
        query = db.table(table).select(columns).eq("author_id", profile["id"])
        return query.order("created_at", desc=True).limit(20).execute().data

    return render(
        request, "profile.html", user, profile=profile,
        rank=ranks_for_users(db, [profile["id"]])[profile["id"]],
        polls=latest("polls", "id, question, created_at"),
        articles=latest("articles", "id, title, created_at"),
    )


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
        return _account(request, db, user, code, errors=[message])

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
    response = redirect("/hesap?ok=parola")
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
        .select("id, username, is_admin, is_columnist, is_banned, avatar")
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
    rows = db.table("users").select("is_admin, avatar").eq("id", str(user_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if action == "ban" and rows[0].get("is_admin"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Admin hesabı engellenemez.")
    db.table("users").update(_ACTIONS[action]).eq("id", str(user_id)).execute()
    if action == "columnist_on":
        notify.became_columnist(db, str(user_id))
    if action == "avatar_reset":
        _remove_photo(db, rows[0].get("avatar"))
    return redirect("/admin")
