from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_dj.matcher import TrackFacts
from app.ai_dj.retrieval import Note
from app.db.models import Track, TrackTimelineEvent
from app.gateway.locking import assert_no_lock


@dataclass(frozen=True)
class TrackInfo:
    facts: TrackFacts
    duration_seconds: int
    bio: str
    notes: tuple[Note, ...]
    audio_url: str | None
    cover_url: str | None


def to_info(track: Track, events: list[TrackTimelineEvent]) -> TrackInfo:
    notes = tuple(
        Note(e.id, str(e.payload.get("text", "")), e.ts_seconds)
        for e in sorted(events, key=lambda e: (e.ts_seconds, e.id))
        if e.payload.get("text")
    )
    return TrackInfo(
        facts=TrackFacts(
            id=track.id,
            title=track.title,
            artist=track.artist,
            bpm=track.bpm,
            camelot_key=track.camelot_key,
            energy=track.energy,
            valence=track.valence,
        ),
        duration_seconds=track.duration_seconds,
        bio=track.artist_bio,
        notes=notes,
        audio_url=track.audio_asset_url,
        cover_url=track.cover_asset_url,
    )


class TrackCatalogue:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker
        self._cache: dict[str, TrackInfo] = {}
        self._loaded_all = False
        self.version = 0

    async def _fetch(self, session: AsyncSession, ids: list[str] | None) -> list[TrackInfo]:
        query = select(Track)
        events_query = select(TrackTimelineEvent)
        if ids is not None:
            query = query.where(Track.id.in_(ids))
            events_query = events_query.where(TrackTimelineEvent.track_id.in_(ids))
        tracks = (await session.execute(query)).scalars().all()
        by_track: dict[str, list[TrackTimelineEvent]] = {}
        for event in (await session.execute(events_query)).scalars():
            by_track.setdefault(event.track_id, []).append(event)
        return [to_info(t, by_track.get(t.id, [])) for t in tracks]

    async def load_all(self) -> None:
        assert_no_lock("database read")
        async with self._sessionmaker() as session:
            self._cache = {info.facts.id: info for info in await self._fetch(session, None)}
        self._loaded_all = True
        self.version += 1

    async def get(self, track_id: str) -> TrackInfo | None:
        cached = self._cache.get(track_id)
        if cached is not None:
            return cached
        assert_no_lock("database read")
        async with self._sessionmaker() as session:
            found = await self._fetch(session, [track_id])
        if found:
            self._cache[track_id] = found[0]
            self.version += 1
            return found[0]
        return None

    async def get_many(self, track_ids: list[str]) -> dict[str, TrackInfo]:
        missing = [t for t in set(track_ids) if t not in self._cache]
        if missing:
            assert_no_lock("database read")
            async with self._sessionmaker() as session:
                for info in await self._fetch(session, missing):
                    self._cache[info.facts.id] = info
                    self.version += 1
        return {t: self._cache[t] for t in track_ids if t in self._cache}

    def cached(self, track_id: str) -> TrackInfo | None:
        return self._cache.get(track_id)

    def infos(self) -> list[TrackInfo]:
        return list(self._cache.values())

    def all_facts(self) -> list[TrackFacts]:
        return [info.facts for info in self._cache.values()]

    async def ensure_all(self) -> list[TrackFacts]:
        if not self._loaded_all:
            await self.load_all()
        return self.all_facts()

    async def refresh(self, track_id: str) -> None:
        assert_no_lock("database read")
        async with self._sessionmaker() as session:
            found = await self._fetch(session, [track_id])
        if found:
            self._cache[track_id] = found[0]
        else:
            self._cache.pop(track_id, None)
        self.version += 1
