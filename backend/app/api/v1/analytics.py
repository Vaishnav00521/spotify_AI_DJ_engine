import contextlib
import uuid
from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, or_, select

from app.auth.deps import LoungeAccess, SessionDep, require_lounge_role
from app.db.models import ChatMessage, SessionSummary, Track, User
from app.errors import validation_error
from app.schemas.analytics import AnalyticsOut, ChatItem, ChatPage
from app.services import analytics as analytics_service
from app.services import tracks as track_service

router = APIRouter(tags=["analytics"])
ParticipantDep = Annotated[LoungeAccess, Depends(require_lounge_role("listener"))]


@router.get("/analytics/lounges/{lounge_id}", response_model=AnalyticsOut)
async def lounge_analytics(
    request: Request, access: ParticipantDep, db: SessionDep
) -> AnalyticsOut:
    lounge = access.lounge
    gateway = request.app.state.gateway
    if lounge.status == "live":
        with contextlib.suppress(Exception):
            await gateway.writer.flush()
        summary = await analytics_service.fresh_summary(db, lounge.id, gateway.clock.wall_ms())
    else:
        stored = await db.get(SessionSummary, lounge.id)
        if stored is not None:
            summary = analytics_service.Summary(
                stored.duration_seconds,
                stored.peak_concurrent,
                stored.battles_held,
                stored.ai_questions,
                stored.tracks_played,
                stored.avg_sentiment,
                list(stored.sentiment_timeline),
            )
        else:
            summary = await analytics_service.fresh_summary(db, lounge.id)
            if lounge.status == "ended":
                await analytics_service.store_summary(db, lounge.id, summary)
                await db.commit()
    events = await analytics_service.load_events(db, lounge.id)
    played_ids = analytics_service.played_track_ids(events, lounge.seed_track_id)
    by_id = {
        t.id: t
        for t in (await db.execute(select(Track).where(Track.id.in_(set(played_ids))))).scalars()
    }
    return AnalyticsOut(
        lounge_id=lounge.id,
        status=lounge.status,
        duration_seconds=summary.duration_seconds,
        peak_concurrent=summary.peak_concurrent,
        battles_held=summary.battles_held,
        ai_questions=summary.ai_questions,
        tracks_played=summary.tracks_played,
        avg_sentiment=float(summary.avg_sentiment) if summary.avg_sentiment is not None else None,
        sentiment_timeline=summary.sentiment_timeline,
        tracks=[track_service.track_out(by_id[i]) for i in played_ids if i in by_id],
    )


@router.get("/lounges/{lounge_id}/chat", response_model=ChatPage)
async def chat_history(
    request: Request,
    access: ParticipantDep,
    db: SessionDep,
    before: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ChatPage:
    with contextlib.suppress(Exception):
        await request.app.state.gateway.writer.flush()
    query = (
        select(ChatMessage, User.display_name)
        .outerjoin(User, User.id == ChatMessage.user_id)
        .where(ChatMessage.lounge_id == access.lounge.id)
    )
    if before is not None:
        try:
            anchor = await db.get(ChatMessage, uuid.UUID(before))
        except ValueError:
            anchor = None
        if anchor is None or anchor.lounge_id != access.lounge.id:
            raise validation_error({"before": "Not a message in this lounge."})
        query = query.where(
            or_(
                ChatMessage.created_at < anchor.created_at,
                and_(ChatMessage.created_at == anchor.created_at, ChatMessage.id < anchor.id),
            )
        )
    rows = (
        await db.execute(
            query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit + 1)
        )
    ).all()
    items = [
        ChatItem(
            message_id=str(m.id),
            type=m.msg_type,
            user_id=str(m.user_id) if m.user_id else None,
            display_name="AI DJ" if m.msg_type == "ai_answer" else name,
            body=m.body,
            sentiment_bucket=m.sentiment_bucket,
            ts_seconds=m.ts_seconds,
            sent_at=int(m.created_at.astimezone(UTC).timestamp() * 1000),
            source_events=list(m.source_events or []),
        )
        for m, name in rows[:limit]
    ]
    return ChatPage(items=items, has_more=len(rows) > limit)
