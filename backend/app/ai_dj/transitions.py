from __future__ import annotations

import asyncio
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai_dj.llm import LLMClient, LLMFailure
from app.ai_dj.matcher import MatchReason, TrackFacts
from app.ai_dj.prompts import (
    TRANSITION_SCHEMA,
    build_transition_input,
    transition_system,
)
from app.ai_dj.retrieval import Note
from app.observability.logging import get_logger
from app.security.sanitize import sanitize_line

log = get_logger("transitions")

WORD_LIMITS = {"quiet": 25, "normal": 25, "chatty": 40}


@dataclass(frozen=True)
class TransitionRequest:
    current: TrackFacts
    nxt: TrackFacts
    reason: MatchReason | None
    notes: tuple[Note, ...] = ()
    verbosity: str = "normal"
    override: bool = False


@dataclass(frozen=True)
class TransitionResult:
    script: str
    source_events: tuple[str, ...]
    generator: str
    latency_ms: int
    fallback_reason: str | None = None


class _ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transitionScript: str = Field(min_length=1, max_length=600)  # noqa: N815
    sourceEvents: list[str] = Field(max_length=20)  # noqa: N815


def word_count(text: str) -> int:
    return len(text.split())


def max_words(verbosity: str) -> int:
    return WORD_LIMITS.get(verbosity, WORD_LIMITS["normal"])


def match_lines(request: TransitionRequest) -> list[str]:
    reason = request.reason
    if reason is None:
        return (
            ["chosen by the host, outside the usual tempo and key rules"]
            if request.override
            else []
        )
    tempo = {
        "same": f"tempo changes by {reason.bpm_delta_pct}%",
        "half_time": f"half-time tempo, {reason.bpm_delta_pct}% off exact half",
        "double_time": f"double-time tempo, {reason.bpm_delta_pct}% off exact double",
    }[reason.bpm_relation]
    return [
        tempo,
        f"key relation: {reason.camelot_relation.value} ({request.current.camelot_key} to "
        f"{request.nxt.camelot_key})",
        f"energy {request.current.energy} to {request.nxt.energy}, fit {reason.energy_fit}",
    ]


_OPENERS = {
    "up": ("Lifting the energy", "Turning it up", "Bringing the heat"),
    "down": ("Easing things down", "Softening the mood", "Letting the room breathe"),
    "hold": ("Keeping the energy up", "Holding the groove", "Staying in the pocket"),
}
_KEY = {
    "identical": "same key",
    "adjacent": "one step round the wheel",
    "relative": "a swing between relative major and minor",
}
_TEMPO = {
    "same_small": "barely a nudge in tempo",
    "same_large": "a gentle shift in tempo",
    "half_time": "dropping into half time",
    "double_time": "doubling the pace",
}


def _pick(options: tuple[str, ...], seed: str) -> str:
    return options[zlib.crc32(seed.encode()) % len(options)]


def template_line(request: TransitionRequest) -> tuple[str, tuple[str, ...]]:
    limit = max_words(request.verbosity)
    cur, nxt = request.current, request.nxt
    seed = f"{cur.id}>{nxt.id}"
    if request.reason is None:
        base = f"Host's pick: {nxt.title} by {nxt.artist} is up next."
    else:
        delta = request.reason.bpm_delta_pct
        gap = nxt.energy - cur.energy
        mood = "up" if gap > 0.05 else "down" if gap < -0.05 else "hold"
        tempo = (
            (_TEMPO["same_small"] if delta < 2 else _TEMPO["same_large"])
            if request.reason.bpm_relation == "same"
            else _TEMPO[request.reason.bpm_relation]
        )
        key = _KEY[request.reason.camelot_relation.value]
        base = f"{_pick(_OPENERS[mood], seed)}: {key} and {tempo}."
    line = base
    used: list[str] = []
    announce = f" Up next, {nxt.title} by {nxt.artist}." if request.reason is not None else ""
    if word_count(base + announce) <= limit:
        line = base + announce
    for note in request.notes:
        extra = f" {note.text.rstrip('.')}."
        if word_count(line + extra) <= limit:
            line += extra
            used.append(note.id)
            break
    return line, tuple(used)


async def generate_transition(
    request: TransitionRequest,
    llm: LLMClient | None,
    *,
    model: str,
    timeout_seconds: float,
    clock: Callable[[], float] = time.monotonic,
) -> TransitionResult:
    started = clock()

    def finish(script: str, sources: tuple[str, ...], generator: str, why: str | None):
        return TransitionResult(script, sources, generator, round((clock() - started) * 1000), why)

    def fallback(why: str) -> TransitionResult:
        script, sources = template_line(request)
        return finish(script, sources, "template", why)

    if llm is None:
        return fallback("no_credential")

    limit = max_words(request.verbosity)
    user = build_transition_input(
        current_title=request.current.title,
        next_title=request.nxt.title,
        next_artist=request.nxt.artist,
        match_lines=match_lines(request),
        notes=request.notes,
    )
    try:
        async with asyncio.timeout(timeout_seconds + 0.25):
            raw = await llm.structured(
                model=model,
                system=transition_system(limit),
                user=user,
                schema=TRANSITION_SCHEMA,
                max_tokens=400,
                timeout_seconds=timeout_seconds,
            )
        answer = _ModelAnswer.model_validate(raw)
    except TimeoutError:
        log.warning("transition_fallback", reason="timeout")
        return fallback("timeout")
    except LLMFailure as failure:
        log.warning("transition_fallback", reason=failure.kind)
        return fallback(failure.kind)
    except ValidationError:
        log.warning("transition_fallback", reason="invalid")
        return fallback("invalid")

    script = sanitize_line(answer.transitionScript)
    if not script or word_count(script) > limit:
        log.warning("transition_fallback", reason="too_long", words=word_count(script))
        return fallback("too_long")

    supplied = {n.id for n in request.notes}
    kept = tuple(dict.fromkeys(s for s in answer.sourceEvents if s in supplied))
    if len(kept) != len(set(answer.sourceEvents)):
        log.warning("unknown_source_ids_removed", removed=len(set(answer.sourceEvents)) - len(kept))
    return finish(script, kept, "claude", None)
