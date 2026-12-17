from __future__ import annotations

import asyncio
import contextlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    ChatMessage,
    DjLounge,
    Interaction,
    QueueEntry,
    QueueEvent,
    QueueVote,
    SoundclashBattle,
    SoundclashCandidate,
    SoundclashVote,
)
from app.gateway.locking import assert_no_lock
from app.observability.logging import get_logger

log = get_logger("batch_writer")


@dataclass(frozen=True)
class LogEvent:
    lounge_id: str
    type: str
    ts: int
    payload: dict[str, Any] = field(default_factory=dict)
    user_id: str | None = None
    state_version: int | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass(frozen=True)
class ChatRow:
    id: uuid.UUID
    lounge_id: str
    user_id: str | None
    msg_type: str
    body: str
    sentiment_score: float | None = None
    sentiment_bucket: str | None = None
    source_events: tuple[str, ...] | None = None
    ts_seconds: int | None = None
    sent_at_ms: int | None = None


@dataclass(frozen=True)
class InteractionRow:
    id: uuid.UUID
    user_id: str
    track_id: str
    lounge_id: str
    played_seconds: int
    completed: bool
    liked: bool
    co_listened_with: tuple[str, ...]


@dataclass(frozen=True)
class BattleRecord:
    id: uuid.UUID
    lounge_id: str
    opened_by: str
    opened_at_ms: int
    closes_at_ms: int
    winning_track_id: str
    tie_broken_by: str | None
    candidates: tuple[tuple[str, str | None, int], ...]
    votes: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class EntryRow:
    id: str
    lounge_id: str
    track_id: str
    position: int
    pinned: bool
    source: str
    added_by: str | None
    status: str
    voters: tuple[str, ...] = ()


@dataclass(frozen=True)
class DirtyRows:
    lounge_id: str
    rows: tuple[EntryRow, ...]
    current_track_id: str | None = None


class DirtySource(Protocol):
    def take_dirty(self) -> list[DirtyRows]: ...

    def restore_dirty(self, dirty: list[DirtyRows]) -> None: ...


class BatchWriter:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        *,
        flush_interval: float = 1.0,
        max_batch: int = 50,
        max_buffer: int = 10_000,
        max_backoff: float = 30.0,
    ) -> None:
        self._sessionmaker = sessionmaker
        self.flush_interval = flush_interval
        self.max_batch = max_batch
        self.max_buffer = max_buffer
        self.max_backoff = max_backoff
        self._events: list[LogEvent] = []
        self._chats: list[ChatRow] = []
        self._interactions: list[InteractionRow] = []
        self._battles: list[BattleRecord] = []
        self._source: DirtySource | None = None
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._stopping = False
        self._backoff = 0.0
        self.dropped = 0
        self.failures = 0
        self.flushes = 0
        self.last_error: str | None = None

    def append(self, event: LogEvent) -> None:
        if len(self._events) >= self.max_buffer:
            if self.dropped == 0 or self.dropped % 1000 == 0:
                log.error("event_buffer_full", limit=self.max_buffer, dropped=self.dropped)
            self.dropped += 1
            return
        self._events.append(event)
        if len(self._events) >= self.max_batch:
            self._wake.set()

    def append_chat(self, row: ChatRow) -> None:
        if len(self._chats) < self.max_buffer:
            self._chats.append(row)
        else:
            self.dropped += 1

    def append_interaction(self, row: InteractionRow) -> None:
        if len(self._interactions) < self.max_buffer:
            self._interactions.append(row)
        else:
            self.dropped += 1

    def append_battle(self, record: BattleRecord) -> None:
        self._battles.append(record)

    def attach(self, source: DirtySource) -> None:
        self._source = source

    @property
    def depth(self) -> int:
        return len(self._events) + len(self._chats) + len(self._interactions) + len(self._battles)

    async def flush(self) -> int:
        assert_no_lock("database write")
        events, self._events = self._events, []
        chats, self._chats = self._chats, []
        interactions, self._interactions = self._interactions, []
        battles, self._battles = self._battles, []
        dirty = self._source.take_dirty() if self._source is not None else []
        if not (events or dirty or chats or interactions or battles):
            return 0
        try:
            async with self._sessionmaker() as session, session.begin():
                for start in range(0, len(events), self.max_batch):
                    await self._insert_events(session, events[start : start + self.max_batch])
                for group in dirty:
                    await self._save_rows(session, group)
                for start in range(0, len(chats), self.max_batch):
                    await self._insert_chats(session, chats[start : start + self.max_batch])
                for start in range(0, len(interactions), self.max_batch):
                    await self._insert_interactions(
                        session, interactions[start : start + self.max_batch]
                    )
                for record in battles:
                    await self._insert_battle(session, record)
        except Exception as exc:
            self._events = events + self._events
            self._chats = chats + self._chats
            self._interactions = interactions + self._interactions
            self._battles = battles + self._battles
            if dirty and self._source is not None:
                self._source.restore_dirty(dirty)
            self.failures += 1
            self.last_error = type(exc).__name__
            log.error("flush_failed", error=type(exc).__name__, buffered=len(self._events))
            raise
        self.flushes += 1
        self._backoff = 0.0
        return len(events)

    @staticmethod
    async def _insert_events(session: AsyncSession, chunk: list[LogEvent]) -> None:
        statement = (
            pg_insert(QueueEvent)
            .values(
                [
                    {
                        "id": e.id,
                        "lounge_id": e.lounge_id,
                        "user_id": uuid.UUID(e.user_id) if e.user_id else None,
                        "type": e.type,
                        "payload": e.payload,
                        "state_version": e.state_version,
                        "ts": e.ts,
                    }
                    for e in chunk
                ]
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await session.execute(statement)

    @staticmethod
    async def _insert_chats(session: AsyncSession, chunk: list[ChatRow]) -> None:
        statement = (
            pg_insert(ChatMessage)
            .values(
                [
                    {
                        "id": c.id,
                        "lounge_id": c.lounge_id,
                        "user_id": uuid.UUID(c.user_id) if c.user_id else None,
                        "msg_type": c.msg_type,
                        "body": c.body,
                        "sentiment_score": c.sentiment_score,
                        "sentiment_bucket": c.sentiment_bucket,
                        "source_events": list(c.source_events) if c.source_events else None,
                        "ts_seconds": c.ts_seconds,
                        **(
                            {"created_at": datetime.fromtimestamp(c.sent_at_ms / 1000, tz=UTC)}
                            if c.sent_at_ms is not None
                            else {}
                        ),
                    }
                    for c in chunk
                ]
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await session.execute(statement)

    @staticmethod
    async def _insert_interactions(session: AsyncSession, chunk: list[InteractionRow]) -> None:
        statement = (
            pg_insert(Interaction)
            .values(
                [
                    {
                        "id": r.id,
                        "user_id": uuid.UUID(r.user_id),
                        "track_id": r.track_id,
                        "lounge_id": r.lounge_id,
                        "played_seconds": r.played_seconds,
                        "completed": r.completed,
                        "liked": r.liked,
                        "co_listened_with": [uuid.UUID(u) for u in r.co_listened_with],
                    }
                    for r in chunk
                ]
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await session.execute(statement)

    @staticmethod
    async def _insert_battle(session: AsyncSession, record: BattleRecord) -> None:
        def when(ms: int) -> datetime:
            return datetime.fromtimestamp(ms / 1000, tz=UTC)

        await session.execute(
            pg_insert(SoundclashBattle)
            .values(
                id=record.id,
                lounge_id=record.lounge_id,
                opened_by=record.opened_by,
                opened_at=when(record.opened_at_ms),
                closes_at=when(max(record.closes_at_ms, record.opened_at_ms + 1)),
                status="resolved",
                winning_track_id=record.winning_track_id,
                tie_broken_by=record.tie_broken_by,
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        candidate_ids: dict[str, uuid.UUID] = {}
        for track_id, submitter, votes in record.candidates:
            candidate_ids[track_id] = uuid.uuid4()
            await session.execute(
                pg_insert(SoundclashCandidate)
                .values(
                    id=candidate_ids[track_id],
                    battle_id=record.id,
                    track_id=track_id,
                    submitted_by_user_id=uuid.UUID(submitter) if submitter else None,
                    vote_count=votes,
                )
                .on_conflict_do_nothing()
            )
        for user_id, track_id in record.votes:
            await session.execute(
                pg_insert(SoundclashVote)
                .values(
                    battle_id=record.id,
                    user_id=uuid.UUID(user_id),
                    candidate_id=candidate_ids[track_id],
                )
                .on_conflict_do_nothing()
            )

    @staticmethod
    async def _save_rows(session: AsyncSession, group: DirtyRows) -> None:
        if group.current_track_id is not None:
            await session.execute(
                update(DjLounge)
                .where(DjLounge.id == group.lounge_id)
                .values(current_track_id=group.current_track_id)
            )
        if not group.rows:
            return
        ordered = sorted(group.rows, key=lambda r: r.status == "queued")
        retired = [r for r in ordered if r.status != "queued"]
        live = [r for r in ordered if r.status == "queued"]
        for rows in (retired, live):
            if not rows:
                continue
            insert = pg_insert(QueueEntry).values(
                [
                    {
                        "id": uuid.UUID(r.id),
                        "lounge_id": r.lounge_id,
                        "track_id": r.track_id,
                        "position": r.position,
                        "vote_count": len(r.voters),
                        "pinned": r.pinned,
                        "source": r.source,
                        "added_by_user_id": uuid.UUID(r.added_by) if r.added_by else None,
                        "status": r.status,
                    }
                    for r in rows
                ]
            )
            await session.execute(
                insert.on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "position": insert.excluded.position,
                        "vote_count": insert.excluded.vote_count,
                        "pinned": insert.excluded.pinned,
                        "status": insert.excluded.status,
                    },
                )
            )
        ids = [uuid.UUID(r.id) for r in ordered]
        await session.execute(delete(QueueVote).where(QueueVote.queue_entry_id.in_(ids)))
        votes = [
            {"queue_entry_id": uuid.UUID(r.id), "user_id": uuid.UUID(u)}
            for r in live
            for u in r.voters
        ]
        if votes:
            await session.execute(pg_insert(QueueVote).values(votes).on_conflict_do_nothing())

    def start(self) -> None:
        if self._task is None:
            self._stopping = False
            self._task = asyncio.create_task(self._run(), name="batch-writer")

    async def _run(self) -> None:
        while not self._stopping:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), timeout=self.flush_interval)
            self._wake.clear()
            try:
                await self.flush()
            except Exception:
                self._backoff = min(self.max_backoff, max(1.0, self._backoff * 2))
                await asyncio.sleep(self._backoff)

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        with contextlib.suppress(Exception):
            await self.flush()

    def stats(self) -> dict[str, Any]:
        return {
            "eventBufferDepth": self.depth,
            "flushes": self.flushes,
            "failures": self.failures,
            "dropped": self.dropped,
        }
