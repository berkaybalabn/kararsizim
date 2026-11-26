"""Singleton Supabase istemcisi.

Backend yalnızca sunucu tarafında çalıştığı için service_role anahtarı kullanılır.
İstemci ilk ihtiyaçta (lazy) oluşturulur; böylece uygulama, anahtarlar eksik olsa bile
başlar ve sağlık kontrolü çalışır, veritabanı gerektiren istekler açık bir hata verir.
"""

from functools import lru_cache

from supabase import Client, create_client

from app.config import get_settings


class DatabaseNotConfigured(RuntimeError):
    pass


@lru_cache
def get_supabase() -> Client:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise DatabaseNotConfigured(
            "SUPABASE_URL ve SUPABASE_SERVICE_ROLE_KEY ortam değişkenleri tanımlanmalı."
        )
    return create_client(settings.supabase_url, settings.supabase_service_role_key)
