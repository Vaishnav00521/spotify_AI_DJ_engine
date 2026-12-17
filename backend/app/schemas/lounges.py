import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.base import ApiModel, RequestModel
from app.security.sanitize import sanitize_line

AiVerbosity = Literal["quiet", "normal", "chatty"]
StrictInt = Annotated[int, Field(strict=True)]


def _in_range(value: int, low: int, high: int, name: str) -> int:
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


class _SettingsRules(RequestModel):
    @field_validator("vibe_profile", check_fields=False)
    @classmethod
    def _vibe(cls, v: str | None) -> str | None:
        if v is None:
            return v
        cleaned = sanitize_line(v)
        if not 1 <= len(cleaned) <= 60:
            raise ValueError("vibeProfile must be 1 to 60 characters")
        return cleaned

    @field_validator("max_participants", check_fields=False)
    @classmethod
    def _max(cls, v: int | None) -> int | None:
        return v if v is None else _in_range(v, 2, 50, "maxParticipants")

    @field_validator("bpm_tolerance_pct", check_fields=False)
    @classmethod
    def _tol(cls, v: int | None) -> int | None:
        return v if v is None else _in_range(v, 1, 8, "bpmTolerancePct")


class LoungeCreate(_SettingsRules):
    seed_track_id: str
    vibe_profile: str
    max_participants: StrictInt = 40
    bpm_tolerance_pct: StrictInt = 8
    soundclash_enabled: bool = True
    ai_verbosity: AiVerbosity = "normal"
    segue_approval_required: bool = False


class LoungeSettingsUpdate(_SettingsRules):
    vibe_profile: str | None = None
    max_participants: StrictInt | None = None
    bpm_tolerance_pct: StrictInt | None = None
    soundclash_enabled: bool | None = None
    ai_verbosity: AiVerbosity | None = None
    segue_approval_required: bool | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> "LoungeSettingsUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide at least one setting to change.")
        if any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("Settings cannot be null.")
        return self


class JoinRequest(RequestModel):
    invite_code: Annotated[str, Field(min_length=1, max_length=32)]


class LoungeCreated(ApiModel):
    lounge_id: str
    invite_code: str
    status: str
    host_user_id: uuid.UUID
    created_at: datetime


class LoungeOut(ApiModel):
    lounge_id: str
    invite_code: str
    vibe_profile: str
    seed_track_id: str
    current_track_id: str | None
    status: str
    max_participants: int
    bpm_tolerance_pct: int
    soundclash_enabled: bool
    ai_verbosity: str
    segue_approval_required: bool
    locked: bool
    host_user_id: uuid.UUID
    lounge_role: str
    participant_count: int
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None


class JoinResult(ApiModel):
    lounge_id: str
    lounge_role: str
    status: str


class ActiveLounge(ApiModel):
    lounge_id: str
    vibe_profile: str
    lounge_role: str
    participant_count: int


class PastLounge(ApiModel):
    lounge_id: str
    vibe_profile: str
    lounge_role: str
    started_at: datetime | None
    ended_at: datetime | None


class Dashboard(ApiModel):
    active_lounges: list[ActiveLounge]
    past_lounges: list[PastLounge]
    taste_profile: dict[str, object] | None
