"""Pydantic istek/yanıt modelleri.

Gizlilik kuralı: istemciye dönen hiçbir modelde `email` alanı bulunmaz.
"""

import re

from pydantic import BaseModel, EmailStr, field_validator
from pydantic_core import PydanticCustomError

from app.security import MAX_PASSWORD_BYTES

USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,24}")
MIN_PASSWORD_LENGTH = 6


class CurrentUser(BaseModel):
    """Şablonlara ve yanıtlara giden tek kullanıcı modeli."""

    id: str
    username: str


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        if not USERNAME_PATTERN.fullmatch(value):
            raise PydanticCustomError(
                "username",
                "Kullanıcı adı 3-24 karakter olmalı; yalnızca küçük harf (a-z), rakam ve alt çizgi içerebilir.",
            )
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < MIN_PASSWORD_LENGTH:
            raise PydanticCustomError("password", "Parola en az 6 karakter olmalı.")
        if len(value.encode()) > MAX_PASSWORD_BYTES:
            raise PydanticCustomError("password", "Parola çok uzun (en fazla 72 bayt).")
        return value
