from typing import Any

from app.schemas.base import ApiModel
from app.schemas.tracks import TrackOut


class AnalyticsOut(ApiModel):
    lounge_id: str
    status: str
    duration_seconds: int
    peak_concurrent: int
    battles_held: int
    ai_questions: int
    tracks_played: int
    avg_sentiment: float | None
    sentiment_timeline: list[dict[str, Any]]
    tracks: list[TrackOut] = []


class ChatItem(ApiModel):
    message_id: str
    type: str
    user_id: str | None
    display_name: str | None
    body: str
    sentiment_bucket: str | None
    ts_seconds: int | None
    sent_at: int
    source_events: list[str]


class ChatPage(ApiModel):
    items: list[ChatItem]
    has_more: bool
