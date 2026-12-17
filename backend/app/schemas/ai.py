from datetime import datetime
from typing import Annotated

from pydantic import Field, field_validator

from app.schemas.base import ApiModel, RequestModel

TrackId = Annotated[str, Field(pattern=r"^t_\d{1,12}$")]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class SegueRequest(RequestModel):
    current_track_id: TrackId
    current_ts: Number
    candidate_track_ids: Annotated[list[TrackId], Field(min_length=1, max_length=50)]
    current_sentiment_score: Number

    @field_validator("current_ts")
    @classmethod
    def _ts(cls, v: float) -> float:
        if not v >= 0:
            raise ValueError("currentTs must be 0 or more")
        return v

    @field_validator("current_sentiment_score")
    @classmethod
    def _sentiment(cls, v: float) -> float:
        if not 0 <= v <= 1:
            raise ValueError("currentSentimentScore must be between 0.0 and 1.0")
        return v

    @field_validator("candidate_track_ids")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("candidateTrackIds must not repeat a track")
        return v


class MatchReasonOut(ApiModel):
    bpm_delta_pct: float
    camelot_relation: str
    energy_fit: float
    bpm_relation: str
    score: float


class RejectedOut(ApiModel):
    track_id: str
    reason: str
    detail: str


class SegueOut(ApiModel):
    selected_track_id: str | None
    match_reason: MatchReasonOut | None
    transition_script: str | None
    source_events: list[str]
    generated_at: datetime
    generator: str | None
    latency_ms: int | None
    no_valid_segue: bool
    search_scope: str
    rejected_candidates: list[RejectedOut]


class AskRequest(RequestModel):
    question: Annotated[str, Field(min_length=1, max_length=300)]


class AskOut(ApiModel):
    question_id: str
    answer: str
    confidence: str
    source_events: list[str]
    generator: str
