from app.schemas.base import ApiModel


class Reason(ApiModel):
    type: str
    text: str


class RecommendedTrack(ApiModel):
    track_id: str
    title: str
    artist: str
    score: float
    reason: Reason


class Recommendations(ApiModel):
    model_version: str
    strategy: str
    items: list[RecommendedTrack]


class RetrainStarted(ApiModel):
    status: str
