from __future__ import annotations

import asyncio
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_dj.selection import NextChoice
from app.ai_dj.sentiment import SentimentWindow
from app.db.models import DjLounge, QueueEntry, QueueVote
from app.gateway.connection_manager import Connection
from app.gateway.locking import assert_no_lock
from app.gateway.queue_state_machine import Entry, Queue, ordered
from app.persistence.batch_writer import DirtyRows, EntryRow

SESSION_HOLD_SECONDS = 30
HOST_GRACE_SECONDS = 30
LOST_AFTER_SECONDS = 15


@dataclass
class RoomSettings:
    bpm_tolerance_pct: int = 8
    segue_approval_required: bool = False
    ai_verbosity: str = "normal"
    soundclash_enabled: bool = True
    locked: bool = False
    max_participants: int = 40


@dataclass
class SessionInfo:
    session_id: str
    conn: Connection | None
    connected_mono: float
    last_ping_mono: float
    rtt_ms: int | None = None
    quality: str = "good"
    seen_ids: deque[str] = field(default_factory=lambda: deque(maxlen=200))


@dataclass
class Participant:
    user_id: str
    display_name: str
    role: str
    muted: bool = False
    sessions: dict[str, SessionInfo] = field(default_factory=dict)
    leave_deadline: float | None = None

    @property
    def connected(self) -> bool:
        return any(s.conn is not None for s in self.sessions.values())

    @property
    def connected_since(self) -> float:
        times = [s.connected_mono for s in self.sessions.values() if s.conn is not None]
        return min(times) if times else float("inf")

    @property
    def quality(self) -> str:
        live = [s for s in self.sessions.values() if s.conn is not None]
        if not live:
            return "lost"
        order = {"good": 0, "fair": 1, "poor": 2, "lost": 3}
        return min(live, key=lambda s: order[s.quality]).quality


@dataclass
class NowPlaying:
    track_id: str
    started_mono: float
    started_wall_ms: int
    duration_seconds: int
    phase: str = "playing"


@dataclass
class Decision:
    for_track_id: str
    choice: NextChoice
    generation: int
    excluded: frozenset[str] = frozenset()
    script: str | None = None
    source_events: tuple[str, ...] = ()
    generator: str | None = None
    latency_ms: int | None = None
    approved: bool = False
    approved_by: str | None = None
    announced: bool = False
    pending_sent: bool = False


@dataclass
class Challenger:
    track_id: str
    user_id: str | None
    display_name: str
    submitted_mono: float


@dataclass
class Battle:
    battle_id: str
    opened_by: str
    opened_wall_ms: int
    closes_wall_ms: int
    closes_mono: float
    candidates: list[Challenger]
    votes: dict[str, str] = field(default_factory=dict)
    status: str = "open"
    tied: tuple[str, ...] = ()
    decide_by_mono: float | None = None
    decide_by_wall_ms: int | None = None
    last_tally_mono: float = -1e9
    tally_dirty: bool = False


@dataclass
class RoomState:
    lounge_id: str
    status: str = "scheduled"
    host_id: str | None = None
    settings: RoomSettings = field(default_factory=RoomSettings)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    version: int = 0
    entries: Queue = ()
    now: NowPlaying | None = None
    decision: Decision | None = None
    decision_generation: int = 0
    history: list[str] = field(default_factory=list)
    participants: dict[str, Participant] = field(default_factory=dict)
    host_state: str = "connected"
    host_deadline: float | None = None
    hold: list[str] | None = None
    battle_winner: str | None = None
    sentiment: float = 0.5
    trend: float = 0.0
    sentiment_window: SentimentWindow = field(default_factory=SentimentWindow)
    last_sentiment_mono: float = -1e9
    last_sentiment_log_mono: float = -1e9
    chat: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=50))
    reactions: dict[str, dict[str, set[str]]] = field(default_factory=dict)
    likes: dict[str, set[str]] = field(default_factory=dict)
    listened: dict[str, float] = field(default_factory=dict)
    last_listen_mono: float | None = None
    battle: Battle | None = None
    challengers: dict[str, Challenger] = field(default_factory=dict)
    battles_held: int = 0
    questions_asked: int = 0
    no_valid_notified_for: str | None = None
    current_track_hint: str | None = None
    current_dirty: bool = False
    feed: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=20))
    session_start_ms: int = 0
    peak_connected: int = 0
    touched: dict[str, Entry] = field(default_factory=dict)
    retired: dict[str, tuple[Entry, str]] = field(default_factory=dict)
    tasks: set[asyncio.Task[Any]] = field(default_factory=set)
    tick_task: asyncio.Task[None] | None = None

    def ordered_entries(self) -> list[Entry]:
        return ordered(self.entries, self.battle_winner, self.hold)

    @property
    def frozen(self) -> bool:
        return self.host_state in ("host_disconnected", "frozen")

    def connected_count(self) -> int:
        return sum(1 for p in self.participants.values() if p.connected)

    def role_of(self, user_id: str) -> str | None:
        p = self.participants.get(user_id)
        return p.role if p else None

    def touch(self, entry: Entry) -> None:
        self.retired.pop(entry.entry_id, None)
        self.touched[entry.entry_id] = entry

    def retire(self, entry: Entry, status: str) -> None:
        self.touched.pop(entry.entry_id, None)
        self.retired[entry.entry_id] = (entry, status)

    def take_dirty(self) -> DirtyRows | None:
        if not self.touched and not self.retired and not self.current_dirty:
            return None
        rows = [
            EntryRow(
                e.entry_id,
                self.lounge_id,
                e.track_id,
                e.position,
                e.pinned,
                e.source,
                e.added_by,
                "queued",
                tuple(sorted(e.voters)),
            )
            for e in self.touched.values()
        ] + [
            EntryRow(
                e.entry_id,
                self.lounge_id,
                e.track_id,
                e.position,
                False,
                e.source,
                e.added_by,
                status,
            )
            for e, status in self.retired.values()
        ]
        current = self.now.track_id if (self.current_dirty and self.now) else None
        self.touched, self.retired, self.current_dirty = {}, {}, False
        return DirtyRows(self.lounge_id, tuple(rows), current)

    def restore_dirty(self, dirty: DirtyRows) -> None:
        if dirty.current_track_id is not None:
            self.current_dirty = True
        for row in dirty.rows:
            if row.status == "queued":
                live = next((e for e in self.entries if e.entry_id == row.id), None)
                if live is not None:
                    self.touched.setdefault(live.entry_id, live)
            else:
                entry = Entry(
                    row.id,
                    row.track_id,
                    row.position,
                    frozenset(row.voters),
                    False,
                    row.source,
                    row.added_by,
                )
                self.retired.setdefault(row.id, (entry, row.status))


class RoomRegistry:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker
        self._rooms: dict[str, RoomState] = {}
        self._creating = asyncio.Lock()

    def get_loaded(self, lounge_id: str) -> RoomState | None:
        return self._rooms.get(lounge_id)

    def rooms(self) -> list[RoomState]:
        return list(self._rooms.values())

    def discard(self, lounge_id: str) -> None:
        self._rooms.pop(lounge_id, None)

    async def get_or_load(self, lounge_id: str) -> RoomState | None:
        room = self._rooms.get(lounge_id)
        if room is not None:
            return room
        assert_no_lock("database read")
        async with self._creating:
            room = self._rooms.get(lounge_id)
            if room is not None:
                return room
            async with self._sessionmaker() as session:
                room = await self._load(session, lounge_id)
            if room is not None:
                self._rooms[lounge_id] = room
            return room

    @staticmethod
    async def _load(session: AsyncSession, lounge_id: str) -> RoomState | None:
        lounge = await session.get(DjLounge, lounge_id)
        if lounge is None:
            return None
        room = RoomState(
            lounge_id=lounge.id,
            status=lounge.status,
            host_id=str(lounge.host_user_id),
            settings=RoomSettings(
                bpm_tolerance_pct=int(lounge.bpm_tolerance_pct),
                segue_approval_required=lounge.segue_approval_required,
                ai_verbosity=lounge.ai_verbosity,
                soundclash_enabled=lounge.soundclash_enabled,
                locked=lounge.locked,
                max_participants=lounge.max_participants,
            ),
        )
        rows = (
            (
                await session.execute(
                    select(QueueEntry)
                    .where(QueueEntry.lounge_id == lounge_id, QueueEntry.status == "queued")
                    .order_by(QueueEntry.position)
                )
            )
            .scalars()
            .all()
        )
        voters: dict[uuid.UUID, set[str]] = {}
        if rows:
            votes = await session.execute(
                select(QueueVote).where(QueueVote.queue_entry_id.in_([r.id for r in rows]))
            )
            for vote in votes.scalars():
                voters.setdefault(vote.queue_entry_id, set()).add(str(vote.user_id))
        room.entries = tuple(
            Entry(
                str(r.id),
                r.track_id,
                r.position,
                frozenset(voters.get(r.id, ())),
                r.pinned,
                r.source,
                str(r.added_by_user_id) if r.added_by_user_id else None,
            )
            for r in rows
        )
        room.current_track_hint = lounge.current_track_id
        return room
