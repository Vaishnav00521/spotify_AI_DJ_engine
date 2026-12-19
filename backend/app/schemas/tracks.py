from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator

from app.ai_dj.camelot import KEY_HELP, is_valid_key
from app.schemas.base import ApiModel, RequestModel
from app.security.sanitize import sanitize_line, sanitize_text

TimelineType = Literal["sample_credit", "trivia", "glossary", "artist_bio"]

Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]


def num(value: Decimal | float) -> int | float:
    d = Decimal(value)
    return int(d) if d == d.to_integral_value() else float(d)


def to_decimal(value: float, places: str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


class AcousticOut(ApiModel):
    bpm: int | float
    camelot_key: str
    energy: int | float
    valence: int | float


class TrackOut(ApiModel):
    track_id: str
    title: str
    artist: str
    duration_seconds: int
    audio_asset_url: str | None
    cover_asset_url: str | None = None
    acoustic: AcousticOut


class TrackDetailOut(TrackOut):
    artist_bio: str


class CompatibleOut(TrackOut):
    bpm_delta_pct: float
    bpm_relation: str
    key_relation: str


class CompatiblePage(ApiModel):
    items: list[CompatibleOut]
    tolerance_pct: int


class LikedPage(ApiModel):
    items: list[TrackOut]


class DeletedTrack(ApiModel):
    track_id: str
    removed_interactions: int


class LikeState(ApiModel):
    track_id: str
    liked: bool


class AudioOut(ApiModel):
    audio_asset_url: str


class CoverOut(ApiModel):
    cover_asset_url: str


class TrackPage(ApiModel):
    items: list[TrackOut]
    next_cursor: str | None


class TimelineItem(ApiModel):
    id: str
    ts: int
    type: TimelineType
    text: str


class AcousticProfileOut(ApiModel):
    track_id: str
    title: str
    artist: str
    acoustic: AcousticOut
    timeline: list[TimelineItem]


class AcousticIn(RequestModel):
    bpm: Number
    camelot_key: str
    energy: Number
    valence: Number

    @field_validator("bpm")
    @classmethod
    def _bpm(cls, v: float) -> float:
        if not v > 0:
            raise ValueError("bpm must be greater than 0")
        if not v <= 300:
            raise ValueError("bpm must be 300 or less")
        return v

    @field_validator("camelot_key")
    @classmethod
    def _key(cls, v: str) -> str:
        if not is_valid_key(v):
            raise ValueError(f"'{v}' is not a valid Camelot key. {KEY_HELP}")
        return v

    @field_validator("energy", "valence")
    @classmethod
    def _unit_interval(cls, v: float, info) -> float:  # type: ignore[no-untyped-def]
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"{info.field_name} must be between 0.0 and 1.0")
        return v


class TrackCreate(RequestModel):
    title: str
    artist: str
    duration_seconds: Annotated[int, Field(strict=True)]
    acoustic: AcousticIn
    artist_bio: str = ""

    @field_validator("title", "artist")
    @classmethod
    def _name(cls, v: str, info) -> str:  # type: ignore[no-untyped-def]
        cleaned = sanitize_line(v)
        if not 1 <= len(cleaned) <= 120:
            raise ValueError(f"{info.field_name} must be 1 to 120 characters")
        return cleaned

    @field_validator("duration_seconds")
    @classmethod
    def _duration(cls, v: int) -> int:
        if not 1 <= v <= 3600:
            raise ValueError("durationSeconds must be between 1 and 3600")
        return v

    @field_validator("artist_bio")
    @classmethod
    def _bio(cls, v: str) -> str:
        cleaned = sanitize_text(v)
        if len(cleaned) > 1000:
            raise ValueError("artistBio must be 1000 characters or fewer")
        return cleaned


class TimelineCreate(RequestModel):
    ts: Annotated[int, Field(strict=True)]
    type: TimelineType
    text: str

    @field_validator("ts")
    @classmethod
    def _ts(cls, v: int) -> int:
        if v < 0:
            raise ValueError("ts must be 0 or more")
        return v

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        cleaned = sanitize_text(v)
        if not 1 <= len(cleaned) <= 500:
            raise ValueError("text must be 1 to 500 characters")
        return cleaned
