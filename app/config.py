from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Ortam değişkenleri. Yerelde `.env`, Vercel'de Dashboard > Environment Variables."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")
    jwt_secret_key: str = Field(default="", alias="JWT_SECRET_KEY")
    environment: str = Field(default="development", alias="ENVIRONMENT")

    jwt_algorithm: str = "HS256"
    access_token_max_age: int = 60 * 60 * 24 * 7  # 7 gün (saniye)
    feed_page_size: int = 20

    @property
    def is_prod(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
