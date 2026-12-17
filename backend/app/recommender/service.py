from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Interaction, Track
from app.observability.logging import get_logger
from app.recommender.features import Item
from app.recommender.model import DEFAULT_ALPHA, Listen, Model

log = get_logger("recommender")
RETRAIN_SECONDS = 600
REASONS = {
    "co_listeners": "Liked by people you have listened with",
    "popular": "Popular with listeners right now",
}


@dataclass(frozen=True)
class Trained:
    model: Model
    version: str
    interactions: int


def _listen(row: Interaction, duration: int) -> Listen:
    return Listen(
        str(row.user_id),
        row.track_id,
        row.played_seconds,
        duration,
        row.completed,
        row.liked,
        tuple(str(u) for u in (row.co_listened_with or [])),
    )


class RecommenderService:
    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], *, interval: float = RETRAIN_SECONDS
    ) -> None:
        self._sessionmaker = sessionmaker
        self._interval = interval
        self.current: Trained | None = None
        self._training: asyncio.Task[Trained] | None = None
        self._loop: asyncio.Task[None] | None = None

    @staticmethod
    async def _load(session: AsyncSession) -> tuple[list[Item], list[Listen]]:
        tracks = (await session.execute(select(Track))).scalars().all()
        items = [
            Item(
                t.id, t.title, t.artist, float(t.bpm), t.camelot_key, float(t.energy),
                float(t.valence), t.duration_seconds,
            )
            for t in tracks
        ]  # fmt: skip
        durations = {t.id: t.duration_seconds for t in tracks}
        rows = (await session.execute(select(Interaction))).scalars().all()
        return items, [_listen(r, durations.get(r.track_id, 120)) for r in rows]

    async def retrain(self) -> Trained:
        async with self._sessionmaker() as session:
            items, listens = await self._load(session)
        model = await asyncio.to_thread(Model, items, listens, alpha=DEFAULT_ALPHA)
        trained = Trained(
            model,
            datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            len(listens),
        )
        self.current = trained
        log.info("recommender_trained", interactions=len(listens), tracks=len(items))
        return trained

    def trigger(self) -> bool:
        if self._training is not None and not self._training.done():
            return False
        self._training = asyncio.get_running_loop().create_task(self._guarded())
        return True

    async def _guarded(self) -> Trained:
        try:
            return await self.retrain()
        except Exception:
            log.exception("recommender_train_failed")
            raise

    async def ensure(self) -> Trained | None:
        if self.current is None:
            with contextlib.suppress(Exception):
                if self._training is not None and not self._training.done():
                    await asyncio.shield(self._training)
                else:
                    await self.retrain()
        return self.current

    def start(self) -> None:
        if self._loop is None:
            self._loop = asyncio.get_running_loop().create_task(self._periodic())

    async def _periodic(self) -> None:
        while True:
            with contextlib.suppress(Exception):
                await self.retrain()
            await asyncio.sleep(self._interval)

    async def stop(self) -> None:
        tasks = [t for t in (self._loop, self._training) if t is not None and not t.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def recommend(self, db: AsyncSession, user_id: Any, limit: int) -> dict[str, Any] | None:
        trained = await self.ensure()
        if trained is None:
            return None
        model = trained.model
        durations = {i.id: i.duration_seconds for i in model.items}
        rows = (
            (await db.execute(select(Interaction).where(Interaction.user_id == user_id)))
            .scalars()
            .all()
        )
        history = [_listen(r, durations.get(r.track_id, 120)) for r in rows]
        recs = model.recommend(history, limit)
        distinct = len({h.track_id for h in history})
        strategy = "hybrid" if distinct >= 3 else "content_only"
        by_id = {i.id: i for i in model.items}
        items = []
        for rec in recs:
            item = by_id[rec.track_id]
            if rec.reason == "similar_to" and rec.anchor_track_id:
                text = f"Similar tempo and key to {by_id[rec.anchor_track_id].title}"
            else:
                text = REASONS[rec.reason]
            items.append(
                {
                    "trackId": item.id,
                    "title": item.title,
                    "artist": item.artist,
                    "score": round(rec.score, 3),
                    "reason": {"type": rec.reason, "text": text},
                }
            )
        return {"modelVersion": trained.version, "strategy": strategy, "items": items}
