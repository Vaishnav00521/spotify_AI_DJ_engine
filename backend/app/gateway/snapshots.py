from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from app.ai_dj.matcher import MatchReason, Rejection, energy_target, evaluate
from app.gateway.catalogue import TrackCatalogue
from app.gateway.clock import Clock
from app.gateway.playback_clock import position
from app.gateway.room_state import RoomState


def match_reason_dict(reason: MatchReason | None) -> dict[str, Any] | None:
    if reason is None:
        return None
    return {
        "bpmDeltaPct": float(reason.bpm_delta_pct),
        "camelotRelation": reason.camelot_relation.value,
        "energyFit": float(reason.energy_fit),
        "bpmRelation": reason.bpm_relation,
        "score": float(reason.score),
    }


def _is_compatible(room: RoomState, catalogue: TrackCatalogue, track_id: str) -> bool:
    if room.now is None:
        return True
    current = catalogue.cached(room.now.track_id)
    candidate = catalogue.cached(track_id)
    if current is None or candidate is None:
        return True
    outcome = evaluate(
        current.facts,
        candidate.facts,
        target_energy=energy_target(current.facts.energy, Decimal("0.5")),
        history=room.history,
        tolerance_pct=Decimal(room.settings.bpm_tolerance_pct),
    )
    return not isinstance(outcome, Rejection)


def queue_items(room: RoomState, catalogue: TrackCatalogue) -> list[dict[str, Any]]:
    return [
        {
            "entryId": e.entry_id,
            "trackId": e.track_id,
            "position": e.position,
            "voteCount": e.vote_count,
            "pinned": e.pinned,
            "compatible": _is_compatible(room, catalogue, e.track_id),
        }
        for e in room.ordered_entries()
    ]


def now_playing_payload(room: RoomState, clock: Clock) -> dict[str, Any] | None:
    if room.now is None:
        return None
    pos = position(room.now.started_mono, clock.mono(), room.now.duration_seconds)
    return {
        "trackId": room.now.track_id,
        "startedAt": room.now.started_wall_ms,
        "durationSeconds": room.now.duration_seconds,
        "currentTs": pos.seconds,
        "phase": room.now.phase,
        "stateVersion": room.version,
    }


def queue_update_payload(
    room: RoomState, catalogue: TrackCatalogue, clock: Clock, reason: str
) -> dict[str, Any]:
    return {
        "queue": queue_items(room, catalogue),
        "nowPlaying": now_playing_payload(room, clock),
        "reason": reason,
        "stateVersion": room.version,
    }


def segue_payload(room: RoomState, clock: Clock) -> dict[str, Any] | None:
    d = room.decision
    if d is None or not d.choice.found or d.choice.track is None:
        return None
    ends_ms = None
    if room.now is not None:
        remaining = max(0.0, room.now.duration_seconds - (clock.mono() - room.now.started_mono))
        ends_ms = clock.wall_ms() + int(remaining * 1000)
    return {
        "selectedTrackId": d.choice.track.id,
        "selectionSource": d.choice.source.value if d.choice.source else None,
        "matchReason": match_reason_dict(d.choice.reason),
        "transitionScript": d.script,
        "generator": d.generator,
        "approved": d.approved,
        "needsApproval": room.settings.segue_approval_required and not d.approved,
        "autoApprovesAt": ends_ms,
    }


def host_payload(room: RoomState, clock: Clock) -> dict[str, Any]:
    payload: dict[str, Any] = {"state": room.host_state, "hostId": room.host_id}
    if room.host_state == "host_disconnected" and room.host_deadline is not None:
        payload["graceEndsAt"] = clock.wall_ms() + int(
            max(0.0, room.host_deadline - clock.mono()) * 1000
        )
    return payload


def participants_payload(room: RoomState) -> list[dict[str, Any]]:
    return [
        {
            "userId": p.user_id,
            "displayName": p.display_name,
            "loungeRole": p.role,
            "muted": p.muted,
            "connectionQuality": p.quality,
        }
        for p in room.participants.values()
        if p.connected
    ]


def settings_payload(room: RoomState) -> dict[str, Any]:
    s = room.settings
    return {
        "soundclashEnabled": s.soundclash_enabled,
        "segueApprovalRequired": s.segue_approval_required,
        "locked": s.locked,
        "aiVerbosity": s.ai_verbosity,
        "bpmTolerancePct": s.bpm_tolerance_pct,
    }


def tracks_payload(room: RoomState, catalogue: TrackCatalogue) -> dict[str, Any]:
    ids = {e.track_id for e in room.entries}
    if room.now is not None:
        ids.add(room.now.track_id)
    if room.decision is not None and room.decision.choice.track is not None:
        ids.add(room.decision.choice.track.id)
    return track_facts(ids, catalogue)


def track_facts(ids: Iterable[str], catalogue: TrackCatalogue) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for track_id in sorted(set(ids)):
        info = catalogue.cached(track_id)
        if info is None:
            continue
        f = info.facts
        out[track_id] = {
            "title": f.title,
            "artist": f.artist,
            "durationSeconds": info.duration_seconds,
            "audioUrl": info.audio_url,
            "coverUrl": info.cover_url,
            "acoustic": {
                "bpm": float(f.bpm),
                "camelotKey": f.camelot_key,
                "energy": float(f.energy),
                "valence": float(f.valence),
            },
        }
    return out


def referenced_track_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and key.lower().endswith("trackid"):
                found.add(item)
            else:
                found |= referenced_track_ids(item)
    elif isinstance(value, list):
        for item in value:
            found |= referenced_track_ids(item)
    return found


def sentiment_payload(room: RoomState, clock: Clock) -> dict[str, Any]:
    current = room.sentiment_window.current(clock.mono())
    return {
        "rollingScore": current.score,
        "windowSeconds": 60,
        "sampleSize": current.sample_size,
        "trend": current.trend,
    }


def chat_payload(room: RoomState) -> list[dict[str, Any]]:
    out = []
    for message in room.chat:
        counts = {
            emoji: len(users)
            for emoji, users in room.reactions.get(message["messageId"], {}).items()
            if users
        }
        out.append({**message, "reactions": counts})
    return out


def clash_payload(room: RoomState, user_id: str) -> dict[str, Any] | None:
    b = room.battle
    if b is None:
        if not room.challengers:
            return None
        return {"status": "collecting", "challengers": challengers_payload(room)}
    payload: dict[str, Any] = {
        "status": b.status,
        "battleId": b.battle_id,
        "candidateTrackIds": [c.track_id for c in b.candidates],
        "closesAt": b.closes_wall_ms,
        "tallies": tallies(b),
        "myVote": b.votes.get(user_id),
        "challengers": challengers_payload(room),
    }
    if b.status == "tie":
        payload["tiedTrackIds"] = list(b.tied)
        payload["decideBy"] = b.decide_by_wall_ms
    return payload


def tallies(battle: Any) -> dict[str, int]:
    counts = {c.track_id: 0 for c in battle.candidates}
    for track_id in battle.votes.values():
        if track_id in counts:
            counts[track_id] += 1
    return counts


def challengers_payload(room: RoomState) -> list[dict[str, Any]]:
    return [
        {"trackId": c.track_id, "submittedBy": c.user_id, "displayName": c.display_name}
        for c in room.challengers.values()
    ]


def snapshot_payload(
    room: RoomState, catalogue: TrackCatalogue, clock: Clock, user_id: str
) -> dict[str, Any]:
    return {
        "stateVersion": room.version,
        "status": room.status,
        "nowPlaying": now_playing_payload(room, clock),
        "queue": queue_items(room, catalogue),
        "segue": segue_payload(room, clock),
        "soundclash": clash_payload(room, user_id),
        "sentiment": sentiment_payload(room, clock),
        "participants": participants_payload(room),
        "chat": chat_payload(room),
        "myEnergyVote": room.sentiment_window.energy_of(user_id),
        "myLikes": [t for t, users in room.likes.items() if user_id in users],
        "aiFeed": list(room.feed),
        "myVotes": [e.entry_id for e in room.entries if user_id in e.voters],
        "settings": settings_payload(room),
        "host": host_payload(room, clock),
        "tracks": tracks_payload(room, catalogue),
        "serverTime": clock.wall_ms(),
    }
