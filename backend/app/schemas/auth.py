import re
import uuid
from datetime import datetime

from pydantic import Field, field_validator

from app.auth.passwords import password_problem
from app.schemas.base import ApiModel, RequestModel
from app.security.sanitize import sanitize_line

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class RegisterRequest(RequestModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    display_name: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.lower()
        if not _EMAIL_RE.fullmatch(v):
            raise ValueError("Enter a valid email address.")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if problem := password_problem(v):
            raise ValueError(problem)
        return v

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, v: str) -> str:
        cleaned = sanitize_line(v)
        if not 1 <= len(cleaned) <= 40:
            raise ValueError("Display name must be 1 to 40 characters.")
        return cleaned


class ProfileUpdate(RequestModel):
    display_name: str

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, v: str) -> str:
        cleaned = sanitize_line(v)
        if not 1 <= len(cleaned) <= 40:
            raise ValueError("Display name must be 1 to 40 characters.")
        return cleaned


class UserOut(ApiModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    created_at: datetime | None = None


class AuthResponse(ApiModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut
