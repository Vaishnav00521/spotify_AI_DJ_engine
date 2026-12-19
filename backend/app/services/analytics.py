from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import QueueEvent, SessionSummary


@dataclass(frozen=True)
class EventRow:
    type: str
    ts: int
    payload: dict[str, Any]


@dataclass(frozen=True)
class Summary:
    duration_seconds: int
    peak_concurrent: int
    battles_held: int
    ai_questions: int
    tracks_played: int
    avg_sentiment: Decimal | None
    sentiment_timeline: list[dict[str, Any]]


def summarise(events: Sequence[EventRow], *, now_ms: int | None = None) -> Summary:
    ordered = sorted(events, key=lambda e: e.ts)
    starts = [e.ts for e in ordered if e.type == "session" and e.payload.get("action") == "start"]
    ends = [e.ts for e in ordered if e.type == "session" and e.payload.get("action") == "end"]
    duration = 0
    if starts:
        finish = ends[-1] if ends else (now_ms if now_ms is not None else ordered[-1].ts)
        duration = max(0, finish - starts[0]) // 1000
    peak = max(
        (int(e.payload.get("participantCount", 0)) for e in ordered if e.type in ("join", "leave")),
        default=0,
    )
    ticks = [e for e in ordered if e.type == "sentimentTick"]
    timeline = [
        {
            "ts": e.ts,
            "score": float(e.payload.get("score", 0.5)),
            "sampleSize": int(e.payload.get("sampleSize", 0)),
        }
        for e in ticks
    ]
    average = None
    if timeline:
        mean = sum(Decimal(str(t["score"])) for t in timeline) / len(timeline)
        average = mean.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return Summary(
        duration_seconds=duration,
        peak_concurrent=peak,
        battles_held=sum(1 for e in ordered if e.type == "battleResolved"),
        ai_questions=sum(1 for e in ordered if e.type == "aiQuestion"),
        tracks_played=(sum(1 for e in ordered if e.type == "segue") + 1) if starts else 0,
        avg_sentiment=average,
        sentiment_timeline=timeline,
    )


def played_track_ids(events: Sequence[EventRow], seed_track_id: str | None) -> list[str]:
    ordered = sorted(events, key=lambda e: e.ts)
    started = any(e.type == "session" and e.payload.get("action") == "start" for e in ordered)
    if not started or seed_track_id is None:
        return []
    later = [
        str(e.payload["toTrackId"])
        for e in ordered
        if e.type == "segue" and e.payload.get("toTrackId")
    ]
    return [seed_track_id, *later]


async def load_events(db: AsyncSession, lounge_id: str) -> list[EventRow]:
    rows = (
        await db.execute(
            select(QueueEvent.type, QueueEvent.ts, QueueEvent.payload)
            .where(QueueEvent.lounge_id == lounge_id)
            .order_by(QueueEvent.ts, QueueEvent.id)
        )
    ).all()
    return [EventRow(r.type, r.ts, dict(r.payload)) for r in rows]


async def store_summary(db: AsyncSession, lounge_id: str, summary: Summary) -> None:
    values = {
        "duration_seconds": summary.duration_seconds,
        "peak_concurrent": summary.peak_concurrent,
        "battles_held": summary.battles_held,
        "ai_questions": summary.ai_questions,
        "tracks_played": summary.tracks_played,
        "avg_sentiment": summary.avg_sentiment,
        "sentiment_timeline": summary.sentiment_timeline,
    }
    await db.execute(
        pg_insert(SessionSummary)
        .values(lounge_id=lounge_id, **values)
        .on_conflict_do_update(index_elements=["lounge_id"], set_=values)
    )


async def fresh_summary(db: AsyncSession, lounge_id: str, now_ms: int | None = None) -> Summary:
    return summarise(await load_events(db, lounge_id), now_ms=now_ms)
