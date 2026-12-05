"""FastAPI bağımlılıkları: veritabanı, oturum ve misafir kimliği."""

from fastapi import Depends, HTTPException, Request, Response, status
from supabase import Client

from app import security
from app.database import get_supabase
from app.schemas import CurrentUser


def get_db() -> Client:
    return get_supabase()


def get_current_user(request: Request, db: Client = Depends(get_db)) -> CurrentUser | None:
    """Hesap her istekte veritabanından okunur: engel, yetki ve parola değişikliği hemen işler."""
    token = request.cookies.get(security.ACCESS_COOKIE)
    if not token:
        return None
    payload = security.decode_access_token(token)
    if payload is None:
        return None
    rows = (
        db.table("users")
        .select("username, is_admin, is_banned, session_version, avatar")
        .eq("id", payload["sub"])
        .limit(1)
        .execute()
        .data
    )
    if not rows or rows[0].get("is_banned"):
        return None
    version = rows[0].get("session_version") or 0
    if payload.get("v", 0) != version:  # parola değişince eski oturumlar düşer
        return None
    return CurrentUser(
        id=payload["sub"],
        username=rows[0]["username"],
        is_admin=bool(rows[0].get("is_admin")),
        session_version=version,
        avatar=rows[0].get("avatar"),
    )


def require_user(user: CurrentUser | None = Depends(get_current_user)) -> CurrentUser:
    """API uçları için: oturum yoksa 401."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Bu işlem için giriş yapmalısınız."
        )
    return user


def get_guest_id(request: Request) -> str | None:
    return security.read_guest_cookie(request.cookies.get(security.GUEST_COOKIE))


def get_or_create_guest_id(request: Request, response: Response) -> str:
    """Geçerli imzalı cookie yoksa yeni guest_id üretip cookie olarak atar.

    Not: Cookie, enjekte edilen `response` üzerine yazılır; endpoint kendi Response
    nesnesini döndürüyorsa cookie'yi o nesneye ayrıca yazmalıdır.
    """
    guest_id = get_guest_id(request)
    if guest_id is None:
        guest_id = security.new_guest_id()
        security.set_guest_cookie(response, guest_id)
    return guest_id
