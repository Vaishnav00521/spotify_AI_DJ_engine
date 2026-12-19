from __future__ import annotations

import asyncio
import os
import statistics
import sys
from decimal import Decimal

from app.ai_dj.llm import build_client
from app.ai_dj.matcher import match_segue
from app.ai_dj.retrieval import transition_notes
from app.ai_dj.transitions import (
    WORD_LIMITS,
    TransitionRequest,
    generate_transition,
    match_lines,
    word_count,
)
from app.config import get_settings
from app.db.session import create_engine, create_sessionmaker
from app.gateway.catalogue import TrackCatalogue


async def main(n: int) -> int:
    settings = get_settings()
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    client = build_client(
        key, settings.llm_endpoint, settings.llm_model_name, settings.llm_provider
    )
    if client is None:
        print("No credential configured: set LLM_API_KEY. Nothing to check.")
        return 2
    engine = create_engine(settings)
    catalogue = TrackCatalogue(create_sessionmaker(engine))
    everything = await catalogue.ensure_all()
    infos = await catalogue.get_many([t.id for t in everything])

    pairs = []
    for cur in everything[:: max(1, len(everything) // n)][:n]:
        decision = match_segue(
            cur,
            [t for t in everything if t.id != cur.id],
            Decimal("0.6"),
            Decimal(0),
            [],
            Decimal(8),
        )
        if decision.selected:
            pairs.append((cur, decision.selected))

    timeout = settings.llm_timeout_seconds
    interval = float(os.environ.get("LLM_CHECK_INTERVAL_SECONDS", "6.5"))
    print(
        f"provider={settings.llm_provider} model={settings.llm_model_name} "
        f"timeout={timeout:g}s spacing={interval:g}s pairs={len(pairs)}"
    )
    rows = []
    for cur, pick in pairs:
        await asyncio.sleep(interval)
        info = infos[pick.track.id]
        notes = tuple(transition_notes(pick.track.id, info.notes, info.bio))
        supplied = {n_.id for n_ in notes}
        request = TransitionRequest(cur, pick.track, pick.reason, notes, "normal")
        res = await generate_transition(
            request,
            client,
            model=settings.llm_model_name,
            timeout_seconds=timeout,
        )
        grounded = set(res.source_events) <= supplied
        words = word_count(res.script)
        rows.append((res, grounded, words))
        print(
            f"{cur.id}->{pick.track.id} generator={res.generator} latency={res.latency_ms}ms "
            f"words={words}/{WORD_LIMITS['normal']} cited={len(res.source_events)} grounded={grounded} "
            f"fallback={res.fallback_reason}"
        )
        print(f"    {res.script}")
        print(
            f"    facts: {cur.title} {cur.bpm} BPM {cur.camelot_key} -> "
            f"{pick.track.title} {pick.track.bpm} BPM {pick.track.camelot_key}"
        )
        print(f"    rules: {'; '.join(match_lines(request))}")
        for note in notes:
            print(f"    note {note.id}: {note.text}")
        print(f"    cited: {', '.join(res.source_events) or 'none'}")
    await engine.dispose()
    closer = getattr(client, "aclose", None)
    if closer is not None:
        await closer()

    live = [r for r in rows if r[0].generator == "llm"]
    lat = sorted(r[0].latency_ms for r in live)
    print("---")
    print(
        f"calls={len(rows)} live_model={len(live)} [{settings.llm_provider}] "
        f"template={len(rows) - len(live)}"
    )
    print(
        f"all grounded={all(r[1] for r in rows)} all within word limit={all(r[2] <= WORD_LIMITS['normal'] for r in rows)}"
    )
    if lat:
        print(f"latency ms: median={int(statistics.median(lat))} max={lat[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 6)))
