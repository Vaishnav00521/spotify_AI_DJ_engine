import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

GLOBAL_ROLES = ("listener", "co_dj", "host", "admin")
LOUNGE_ROLES = ("listener", "co_dj", "host")
LOUNGE_STATUSES = ("scheduled", "live", "ended")
AI_VERBOSITIES = ("quiet", "normal", "chatty")
TIMELINE_TYPES = ("sample_credit", "trivia", "glossary", "artist_bio")
QUEUE_STATUSES = ("queued", "played", "removed")
QUEUE_SOURCES = ("user", "ai", "battle")
BATTLE_OPENERS = ("host", "co_dj", "ai")
BATTLE_STATUSES = ("open", "resolved")
TIE_BREAKERS = ("host", "ai")
MESSAGE_TYPES = ("chat", "ai_answer", "system", "dj_announcement")
SENTIMENT_BUCKETS = ("positive", "neutral", "negative")
EVENT_TYPES = (
    "vote", "reorder", "segue", "battleOpened", "battleVote", "battleResolved", "chat",
    "sentimentTick", "join", "leave", "hostStatus", "aiQuestion", "moderation",
    "energyVote", "reaction", "session",
)  # fmt: skip
CAMELOT_REGEX = r"^(1[0-2]|[1-9])[AB]$"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )  # fmt: skip


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("role", GLOBAL_ROLES), name="role"),
        CheckConstraint("char_length(display_name) BETWEEN 1 AND 40", name="display_name_length"),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(
        Text, nullable=False, default="listener", server_default="listener"
    )
    preferences: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = _now()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_user_id", "user_id"),
        Index("ix_refresh_tokens_family_id", "family_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("refresh_tokens.id"))
    created_at: Mapped[datetime] = _now()
