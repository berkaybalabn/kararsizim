"""Kayıt, giriş ve çıkış işlemleri."""

import logging

from fastapi import APIRouter, Depends, Form, Request, status
from postgrest.exceptions import APIError
from pydantic import ValidationError
from supabase import Client

from app import ratelimit, security
from app.dependencies import get_db, get_guest_id
from app.routers.pages import redirect, render
from app.schemas import RegisterRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_FAILED = "E-posta/kullanıcı adı veya parola hatalı."
UNIQUE_VIOLATION = "23505"

# Kayıtlı olmayan hesapta da bcrypt çalıştırılır; yanıt süresinden
# bir e-postanın kayıtlı olup olmadığı anlaşılmasın.
_DUMMY_HASH = security.hash_password("kararsizim-dummy-password")


def _validation_messages(error: ValidationError) -> list[str]:
    messages = []
    for item in error.errors():
        if item["loc"][0] == "email":
            messages.append("Geçerli bir e-posta adresi girin.")
        else:
            messages.append(item["msg"])
    return messages


def _sign_in(request: Request, db: Client, user_id: str, username: str, target: str, version: int = 0):
    """Misafir oylarını hesaba aktarır, oturum cookie'sini atar ve yönlendirir."""
    guest_id = get_guest_id(request)
    if guest_id:
        try:
            db.rpc("merge_guest_votes", {"p_user_id": user_id, "p_guest_id": guest_id}).execute()
        except Exception:  # Aktarım başarısız olsa da giriş engellenmez.
            logger.exception("Misafir oyları aktarılamadı")
    response = redirect(target)
    security.set_auth_cookie(response, security.create_access_token(user_id, username, version))
    return response


@router.post("/register")
def register(
    request: Request,
    email: str = Form(""),
    username: str = Form(""),
    password: str = Form(""),
    db: Client = Depends(get_db),
):
    def failed(errors: list[str], status_code: int):
        # E-posta bilinçli olarak forma geri yazılmaz (istemciye hiçbir koşulda gönderilmez).
        return render(
            request, "register.html", status_code=status_code, errors=errors, username=username
        )

    if not ratelimit.allowed(db, "register", ratelimit.client_ip(request)):
        return failed([ratelimit.TOO_MANY], status.HTTP_429_TOO_MANY_REQUESTS)

    try:
        data = RegisterRequest(email=email, username=username, password=password)
    except ValidationError as error:
        return failed(_validation_messages(error), status.HTTP_400_BAD_REQUEST)

    try:
        result = (
            db.table("users")
            .insert(
                {
                    "email": data.email,
                    "username": data.username,
                    "password_hash": security.hash_password(data.password),
                }
            )
            .execute()
        )
    except APIError as error:
        if error.code != UNIQUE_VIOLATION:
            raise
        if "users_username_key" in (error.message or ""):
            message = "Bu kullanıcı adı alınmış."
        else:
            message = "Bu e-posta adresiyle zaten bir hesap var."
        return failed([message], status.HTTP_409_CONFLICT)

    return _sign_in(request, db, result.data[0]["id"], data.username, "/")


@router.post("/login")
def login(
    request: Request,
    identifier: str = Form(""),
    password: str = Form(""),
    next: str = Form("/"),
    db: Client = Depends(get_db),
):
    target = security.safe_next(next)
    # Kullanıcı adında "@" bulunamaz; baştaki "@" atıldıktan sonra kalan "@" e-posta demektir.
    value = identifier.strip().lower().removeprefix("@")
    column = "email" if "@" in value else "username"
    ip = ratelimit.client_ip(request)
    if not (ratelimit.allowed(db, "login_ip", ip) and ratelimit.allowed(db, "login", f"{ip}:{value}")):
        return render(
            request, "login.html", status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            errors=[ratelimit.TOO_MANY], next_url=target,
        )
    result = (
        db.table("users")
        .select("id, username, password_hash, is_banned, session_version")
        .eq(column, value)
        .limit(1)
        .execute()
    )
    user = result.data[0] if result.data else None
    password_ok = security.verify_password(
        password, user["password_hash"] if user else _DUMMY_HASH
    )
    if not user or not password_ok:
        return render(
            request,
            "login.html",
            status_code=status.HTTP_401_UNAUTHORIZED,
            errors=[LOGIN_FAILED],
            next_url=target,
        )
    if user.get("is_banned"):  # yalnızca doğru parolayı bilen görür
        return render(
            request, "login.html", status_code=status.HTTP_403_FORBIDDEN,
            errors=["Bu hesap engellendi."], next_url=target,
        )
    return _sign_in(
        request, db, user["id"], user["username"], target, user.get("session_version") or 0
    )


@router.post("/logout")
def logout():
    response = redirect("/")
    security.clear_auth_cookie(response)
    return response
