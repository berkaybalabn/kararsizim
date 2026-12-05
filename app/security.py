"""Parola hashleme, JWT üretimi/doğrulama ve cookie yardımcıları."""

import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Response

from app.config import get_settings

ACCESS_COOKIE = "access_token"
GUEST_COOKIE = "guest_id"
GUEST_MAX_AGE = 60 * 60 * 24 * 365  # 1 yıl
MAX_PASSWORD_BYTES = 72  # bcrypt sınırı


class SecurityNotConfigured(RuntimeError):
    pass


def _secret() -> str:
    secret = get_settings().jwt_secret_key
    if not secret:
        raise SecurityNotConfigured("JWT_SECRET_KEY ortam değişkeni tanımlanmalı.")
    return secret


# ---------------------------------------------------------------- Parola
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode()
    if len(encoded) > MAX_PASSWORD_BYTES:
        return False
    return bcrypt.checkpw(encoded, password_hash.encode())


# ---------------------------------------------------------------- JWT oturumu
def create_access_token(user_id: str, username: str, session_version: int = 0) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.access_token_max_age)
    payload = {"sub": str(user_id), "username": username, "v": session_version, "exp": expires}
    return jwt.encode(payload, _secret(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            _secret(),
            algorithms=[get_settings().jwt_algorithm],
            options={"require": ["sub", "username", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None


def set_auth_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.is_prod,
        max_age=settings.access_token_max_age,
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(
        key=ACCESS_COOKIE, httponly=True, samesite="lax", secure=get_settings().is_prod
    )


# ---------------------------------------------------------------- Misafir kimliği
def _guest_signature(guest_id: str) -> str:
    # "guest:" öneki, bu imzanın başka bir amaçla üretilmiş imzalarla karışmasını önler.
    return hmac.new(_secret().encode(), f"guest:{guest_id}".encode(), hashlib.sha256).hexdigest()


def new_guest_id() -> str:
    return str(uuid.uuid4())


def sign_guest_id(guest_id: str) -> str:
    return f"{guest_id}.{_guest_signature(guest_id)}"


def read_guest_cookie(value: str | None) -> str | None:
    """İmzalı cookie değerinden guest_id'yi döner; imza geçersizse None."""
    if not value:
        return None
    guest_id, _, signature = value.partition(".")
    if not signature or not hmac.compare_digest(
        signature.encode(), _guest_signature(guest_id).encode()
    ):
        return None
    return guest_id


def set_guest_cookie(response: Response, guest_id: str) -> None:
    response.set_cookie(
        key=GUEST_COOKIE,
        value=sign_guest_id(guest_id),
        httponly=True,
        samesite="lax",
        secure=get_settings().is_prod,
        max_age=GUEST_MAX_AGE,
    )


# ---------------------------------------------------------------- Yönlendirme
def safe_next(target: str | None, default: str = "/") -> str:
    """Yalnızca site içi yollara izin verir (açık yönlendirme koruması)."""
    if (
        not target
        or not target.startswith("/")
        or target.startswith("//")
        or "\\" in target
        or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in target)
    ):
        return default
    return target
