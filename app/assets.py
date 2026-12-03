"""Statik dosya adreslerine içerik özeti ekler (güncelleme sonrası eski önbelleği kırar)."""

import hashlib
from functools import lru_cache

from app.config import BASE_DIR, get_settings


def _digest(path: str) -> str:
    return hashlib.sha256((BASE_DIR / "static" / path).read_bytes()).hexdigest()[:10]


_cached_digest = lru_cache(_digest)


def static_url(path: str) -> str:
    # Geliştirmede dosya her seferinde okunur ki değişiklik hemen yansısın.
    digest = _cached_digest if get_settings().is_prod else _digest
    return f"/static/{path}?v={digest(path)}"
