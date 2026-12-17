import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    String,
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


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        CheckConstraint("duration_seconds > 0", name="duration_positive"),
        CheckConstraint("bpm > 0 AND bpm <= 300", name="bpm_range"),
        CheckConstraint(f"camelot_key ~ '{CAMELOT_REGEX}'", name="camelot_key_valid"),
        CheckConstraint("energy BETWEEN 0 AND 1", name="energy_range"),
        CheckConstraint("valence BETWEEN 0 AND 1", name="valence_range"),
        Index("ix_tracks_camelot_key_bpm", "camelot_key", "bpm"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    artist: Mapped[str] = mapped_column(Text, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    audio_asset_url: Mapped[str | None] = mapped_column(Text)
    bpm: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    camelot_key: Mapped[str] = mapped_column(String(3), nullable=False)
    energy: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    valence: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    artist_bio: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")


class TrackTimelineEvent(Base):
    __tablename__ = "track_timeline_events"
    __table_args__ = (
        CheckConstraint("ts_seconds >= 0", name="ts_non_negative"),
        CheckConstraint(_in("event_type", TIMELINE_TYPES), name="event_type"),
        Index("ix_track_timeline_events_track_id_ts_seconds", "track_id", "ts_seconds"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    track_id: Mapped[str] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    ts_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class DjLounge(Base):
    __tablename__ = "dj_lounges"
    __table_args__ = (
        CheckConstraint(_in("status", LOUNGE_STATUSES), name="status"),
        CheckConstraint("max_participants BETWEEN 2 AND 50", name="max_participants_range"),
        CheckConstraint("bpm_tolerance_pct BETWEEN 1 AND 8", name="bpm_tolerance_range"),
        CheckConstraint(_in("ai_verbosity", AI_VERBOSITIES), name="ai_verbosity"),
        CheckConstraint(
            "ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at",
            name="ended_after_started",
        ),
        Index("ix_dj_lounges_host_user_id", "host_user_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    host_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    invite_code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    vibe_profile: Mapped[str] = mapped_column(Text, nullable=False)
    seed_track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    current_track_id: Mapped[str | None] = mapped_column(ForeignKey("tracks.id"))
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="scheduled", server_default="scheduled"
    )
    max_participants: Mapped[int] = mapped_column(
        Integer, nullable=False, default=40, server_default="40"
    )
    bpm_tolerance_pct: Mapped[int] = mapped_column(
        Integer, nullable=False, default=8, server_default="8"
    )
    soundclash_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    ai_verbosity: Mapped[str] = mapped_column(
        Text, nullable=False, default="normal", server_default="normal"
    )
    segue_approval_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = _now()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoungeParticipant(Base):
    __tablename__ = "lounge_participants"
    __table_args__ = (
        PrimaryKeyConstraint("lounge_id", "user_id"),
        CheckConstraint(_in("lounge_role", LOUNGE_ROLES), name="lounge_role"),
        Index("ix_lounge_participants_user_id", "user_id"),
        Index(
            "uq_lounge_participants_one_host",
            "lounge_id",
            unique=True,
            postgresql_where=text("lounge_role = 'host'"),
        ),  # fmt: skip
    )

    lounge_id: Mapped[str] = mapped_column(ForeignKey("dj_lounges.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lounge_role: Mapped[str] = mapped_column(
        Text, nullable=False, default="listener", server_default="listener"
    )
    muted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    removed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
