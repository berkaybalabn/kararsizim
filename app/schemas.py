"""Pydantic istek/yanıt modelleri.

Gizlilik kuralı: istemciye dönen hiçbir modelde `email` alanı bulunmaz.
"""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, field_validator
from pydantic_core import PydanticCustomError

from app.security import MAX_PASSWORD_BYTES

USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,24}")
MIN_PASSWORD_LENGTH = 6
QUESTION_MIN, QUESTION_MAX = 5, 280
CHOICE_MAX = 100
COMMENT_MAX = 280
TITLE_MIN, TITLE_MAX = 5, 120
BODY_MIN, BODY_MAX = 200, 5000
MIN_CHOICES, MAX_CHOICES = 2, 5


def _clean_line(value: str) -> str:
    """Satır sonu ve fazla boşlukları tek boşluğa indirir; NUL karakterini atar."""
    return " ".join(value.replace("\x00", "").split())


class CurrentUser(BaseModel):
    """Şablonlara ve yanıtlara giden tek kullanıcı modeli."""

    id: str
    username: str
    is_admin: bool = False
    avatar: str | None = None
    session_version: int = 0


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


class PollCreate(BaseModel):
    question: str
    choices: list[str]

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = _clean_line(value)
        if not QUESTION_MIN <= len(value) <= QUESTION_MAX:
            raise PydanticCustomError("question", "Soru 5 ile 280 karakter arasında olmalı.")
        return value

    @field_validator("choices")
    @classmethod
    def validate_choices(cls, values: list[str]) -> list[str]:
        filled = [cleaned for cleaned in map(_clean_line, values) if cleaned]
        if not MIN_CHOICES <= len(filled) <= MAX_CHOICES:
            raise PydanticCustomError("choices", "En az 2, en fazla 5 dolu seçenek girmelisin.")
        if any(len(choice) > CHOICE_MAX for choice in filled):
            raise PydanticCustomError("choices", "Her seçenek en fazla 100 karakter olabilir.")
        return filled


class CommentCreate(BaseModel):
    body: str

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        value = _clean_line(value)
        if not 1 <= len(value) <= COMMENT_MAX:
            raise PydanticCustomError("body", "Yorum 1 ile 280 karakter arasında olmalı.")
        return value


class ArticleCreate(BaseModel):
    title: str
    body: str

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = _clean_line(value)
        if not TITLE_MIN <= len(value) <= TITLE_MAX:
            raise PydanticCustomError("title", "Başlık 5 ile 120 karakter arasında olmalı.")
        return value

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        # Paragraflar korunur; tarayıcının CRLF'i tek karakter sayılır.
        value = value.replace("\r\n", "\n").replace("\x00", "").strip()
        if not BODY_MIN <= len(value) <= BODY_MAX:
            raise PydanticCustomError("body", "Yazı 200 ile 5000 karakter arasında olmalı.")
        return value


# ---------------------------------------------------------------- Oylama
def percentage(votes: int, total: int) -> float:
    return round(votes * 100 / total, 1) if total else 0.0


class VoteRequest(BaseModel):
    choice_id: UUID


class ChoiceResult(BaseModel):
    id: str
    text: str
    votes: int
    percentage: float


class VoteResponse(BaseModel):
    status: Literal["success"] = "success"
    poll_id: str
    selected_choice_id: str
    total_votes: int
    choices: list[ChoiceResult]

    @classmethod
    def from_results(cls, results: dict, selected_choice_id: str) -> "VoteResponse":
        """`get_poll_results` çıktısından yanıt üretir."""
        total = results["total_votes"]
        return cls(
            poll_id=results["poll_id"],
            selected_choice_id=selected_choice_id,
            total_votes=total,
            choices=[
                ChoiceResult(
                    id=choice["id"],
                    text=choice["text"],
                    votes=choice["votes"],
                    percentage=percentage(choice["votes"], total),
                )
                for choice in results["choices"]
            ],
        )
