from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_dj.matcher import RankedCandidate, Rejection, TrackFacts, match_segue
from app.ai_dj.retrieval import transition_notes
from app.ai_dj.selection import RECENT_EXCLUDED
from app.ai_dj.transitions import TransitionRequest, generate_transition
from app.auth.deps import LoungeAccess
from app.db.models import DjLounge, QueueEntry
from app.errors import AppError, conflict, validation_error
from app.gateway.service import GatewayError, GatewayService
from app.gateway.snapshots import match_reason_dict
from app.schemas.ai import AskOut, MatchReasonOut, RejectedOut, SegueOut, SegueRequest


async def _next_up_ids(gw: GatewayService, db: AsyncSession, lounge_id: str) -> list[str]:
    room = gw.registry.get_loaded(lounge_id)
    if room is not None:
        return [e.track_id for e in room.ordered_entries()]
    rows = await db.execute(
        select(QueueEntry.track_id)
        .where(QueueEntry.lounge_id == lounge_id, QueueEntry.status == "queued")
        .order_by(QueueEntry.position)
    )
    return list(rows.scalars())


async def decide_segue(
    gw: GatewayService, db: AsyncSession, lounge: DjLounge, body: SegueRequest
) -> SegueOut:
    infos = await gw.catalogue.get_many([body.current_track_id, *body.candidate_track_ids])
    unknown = [t for t in [body.current_track_id, *body.candidate_track_ids] if t not in infos]
    if unknown:
        field = "currentTrackId" if body.current_track_id in unknown else "candidateTrackIds"
        raise validation_error({field: f"Unknown track '{unknown[0]}'."})
    current_info = infos[body.current_track_id]
    if body.current_ts > current_info.duration_seconds:
        raise validation_error(
            {"currentTs": f"currentTs must be 0 to {current_info.duration_seconds} for this track"}
        )
    current = current_info.facts
    candidates = [infos[t].facts for t in body.candidate_track_ids]

    room = gw.registry.get_loaded(lounge.id)
    history = list(room.history) if room else []
    trend = Decimal(str(room.trend)) if room else Decimal(0)
    tolerance = Decimal(lounge.bpm_tolerance_pct)
    sentiment = Decimal(str(body.current_sentiment_score))

    first = match_segue(current, candidates, sentiment, trend, history, tolerance)
    rejected: list[Rejection] = list(first.rejected)
    selected: RankedCandidate | None = first.selected
    scope = "candidates"

    if selected is None:
        considered = {current.id, *body.candidate_track_ids}
        queued = await _next_up_ids(gw, db, lounge.id)
        queue_infos = await gw.catalogue.get_many([t for t in queued if t not in considered])
        pool = [queue_infos[t].facts for t in queued if t in queue_infos and t not in considered]
        widened = match_segue(current, pool, sentiment, trend, history, tolerance)
        if widened.selected is not None:
            selected, scope = widened.selected, "next_up"
        else:
            considered |= {t.id for t in pool}
            skip = considered | set(history[-RECENT_EXCLUDED:])
            everything: list[TrackFacts] = await gw.catalogue.ensure_all()
            wide = match_segue(
                current,
                [t for t in everything if t.id not in skip],
                sentiment,
                trend,
                history,
                tolerance,
            )
            if wide.selected is not None:
                selected, scope = wide.selected, "catalogue"
            else:
                scope = "catalogue"

    now = datetime.now(UTC)
    rejected_out = [
        RejectedOut(track_id=r.track_id, reason=r.reason.value, detail=r.detail) for r in rejected
    ]
    if selected is None:
        return SegueOut(
            selected_track_id=None,
            match_reason=None,
            transition_script=None,
            source_events=[],
            generated_at=now,
            generator=None,
            latency_ms=None,
            no_valid_segue=True,
            search_scope=scope,
            rejected_candidates=rejected_out,
        )

    next_info = await gw.catalogue.get(selected.track.id)
    assert next_info is not None
    text = await generate_transition(
        TransitionRequest(
            current=current,
            nxt=selected.track,
            reason=selected.reason,
            notes=tuple(transition_notes(selected.track.id, next_info.notes, next_info.bio)),
            verbosity=lounge.ai_verbosity,
        ),
        gw.llm_for(lounge.id),
        model=gw.settings.llm_model_name,
        timeout_seconds=gw.settings.llm_timeout_seconds,
    )
    reason = match_reason_dict(selected.reason)
    assert reason is not None
    return SegueOut(
        selected_track_id=selected.track.id,
        match_reason=MatchReasonOut(
            bpm_delta_pct=reason["bpmDeltaPct"],
            camelot_relation=reason["camelotRelation"],
            energy_fit=reason["energyFit"],
            bpm_relation=reason["bpmRelation"],
            score=reason["score"],
        ),
        transition_script=text.script,
        source_events=list(text.source_events),
        generated_at=now,
        generator=text.generator,
        latency_ms=text.latency_ms,
        no_valid_segue=False,
        search_scope=scope,
        rejected_candidates=rejected_out,
    )


_ASK_STATUS = {"RATE_LIMITED": 429, "MUTED": 403, "INVALID_PAYLOAD": 422}


async def ask_dj(gw: GatewayService, access: LoungeAccess, question: str) -> AskOut:
    room = gw.registry.get_loaded(access.lounge.id)
    if room is None or room.status != "live":
        raise conflict("LOUNGE_NOT_LIVE", "The lounge is not live yet.")
    user_id = str(access.user.id)
    member = room.participants.get(user_id)
    try:
        out = await gw.ask.ask(
            room, user_id, access.user.display_name, question, muted=bool(member and member.muted)
        )
    except GatewayError as err:
        headers = {"Retry-After": "5"} if err.code == "RATE_LIMITED" else None
        raise AppError(
            _ASK_STATUS.get(err.code, 400), err.code, err.message, headers=headers
        ) from err
    return AskOut(
        question_id=out["questionId"],
        answer=out["answer"],
        confidence=out["confidence"],
        source_events=out["sourceEvents"],
        generator=out["generator"],
    )
