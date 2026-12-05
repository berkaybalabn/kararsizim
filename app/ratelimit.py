"""Veritabanı tabanlı istek sınırı (sunucusuz ortamda bellek sayacı işe yaramaz)."""

import hashlib
import hmac

from fastapi import HTTPException, Request, status
from supabase import Client

from app.config import get_settings

TOO_MANY = "Çok fazla deneme yaptın. Biraz bekleyip tekrar dene."

# eylem: (en fazla istek, pencere saniyesi)
LIMITS = {
    "login": (10, 900),       # IP + hesap
    "login_ip": (60, 900),
    "register": (20, 3600),   # aynı Wi-Fi'daki arkadaşlar tek IP görünür
    "poll": (10, 3600),
    "comment": (20, 600),
    "password": (5, 900),
    "profile": (10, 3600),
    "chat": (10, 30),
    "reaction": (30, 60),
    "article": (3, 86400),
}


def client_ip(request: Request) -> str:
    # Vercel gerçek istemci adresini bu başlığın başına yazar.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "")


def allowed(db: Client, action: str, subject: str) -> bool:
    limit, window = LIMITS[action]
    # IP ve hesap bilgisi düz metin saklanmaz.
    digest = hmac.new(
        get_settings().jwt_secret_key.encode(), f"rate:{action}:{subject}".encode(), hashlib.sha256
    ).hexdigest()
    return bool(
        db.rpc("hit_rate_limit", {"p_key": digest, "p_max": limit, "p_window_seconds": window})
        .execute()
        .data
    )


def enforce(db: Client, action: str, subject: str) -> None:
    if not allowed(db, action, subject):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)
