from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_dj.llm import LLMClient
from app.ai_dj.transitions import TransitionResult
from app.auth.ratelimit import SlidingWindowLimiter
from app.auth.rbac import has_at_least
from app.auth.tokens import decode_access_token
from app.config import Settings
from app.db.models import DjLounge, LoungeParticipant
from app.errors import AppError
from app.gateway import queue_state_machine as qsm
from app.gateway import snapshots
from app.gateway.catalogue import TrackCatalogue
from app.gateway.clock import Clock
from app.gateway.connection_manager import CLOSE_REPLACED, Connection, ConnectionManager
from app.gateway.events import (
    EVENT_PERMISSIONS,
    QUEUE_CHANGING,
    TOKEN_EXEMPT,
    AddPayload,
    AuthRefreshPayload,
    BadMessage,
    EntryPayload,
    Ev,
    PingPayload,
    encode,
    parse_message,
)
from app.gateway.locking import assert_no_lock, hold_lock
from app.gateway.room_state import (
    LOST_AFTER_SECONDS,
    SESSION_HOLD_SECONDS,
    Participant,
    RoomRegistry,
    RoomState,
    SessionInfo,
)
from app.observability.logging import get_logger
from app.persistence.batch_writer import BatchWriter, LogEvent

log = get_logger("gateway")

Effect = Callable[[], Awaitable[None]]
VOTE_LIMIT = (10, 5.0)


class GatewayError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ConnectInfo:
    user_id: str
    display_name: str
    role: str
    muted: bool = False


def quality_for(rtt_ms: int) -> str:
    return "good" if rtt_ms < 100 else "fair" if rtt_ms < 300 else "poor"


class GatewayService:
    def __init__(
        self,
        *,
        settings: Settings,
        sessionmaker: async_sessionmaker[AsyncSession],
        registry: RoomRegistry,
        manager: ConnectionManager,
        catalogue: TrackCatalogue,
        writer: BatchWriter,
        llm: LLMClient | None,
        clock: Clock,
        autotick: bool = True,
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
    ) -> None:
        self.settings = settings
        self.sessionmaker = sessionmaker
        self.registry = registry
        self.manager = manager
        self.catalogue = catalogue
        self.writer = writer
        self.llm = llm
        self.clock = clock
        self.autotick = autotick
        self.new_id = new_id
        self.vote_limiter = SlidingWindowLimiter(
            *VOTE_LIMIT, clock=clock.mono, enabled=settings.rate_limit_enabled
        )
        self._scripts: dict[tuple[str, str, str], TransitionResult] = {}
        self.last_tick_mono: float | None = None
        writer.attach(_WriterSource(registry))

    def _wall(self) -> int:
        return self.clock.wall_ms()

    def _msg(self, room: RoomState, event: str, payload: dict[str, Any]) -> str:
        return encode(event, room.lounge_id, payload, self._wall())

    def _broadcast(self, room: RoomState, event: str, payload: dict[str, Any]) -> None:
        if not (event == Ev.QUEUE_UPDATE and payload.get("reason") == "vote"):
            tracks = snapshots.track_facts(snapshots.referenced_track_ids(payload), self.catalogue)
            if tracks:
                payload = {**payload, "tracks": tracks}
        self.manager.broadcast(room.lounge_id, self._msg(room, event, payload))

    def _system(self, room: RoomState, code: str, text: str) -> None:
        self._broadcast(room, Ev.SYSTEM, {"code": code, "text": text})

    def _log(self, room: RoomState, type_: str, payload: dict[str, Any], actor: str | None) -> None:
        self.writer.append(
            LogEvent(room.lounge_id, type_, self._wall(), payload, actor, room.version)
        )

    def _spawn(self, room: RoomState, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.get_running_loop().create_task(coro)
        room.tasks.add(task)
        task.add_done_callback(room.tasks.discard)

    async def settle(self, room: RoomState) -> None:
        while room.tasks:
            await asyncio.gather(*list(room.tasks), return_exceptions=True)

    def _commit(
        self,
        room: RoomState,
        reason: str,
        actor: str | None,
        events: list[tuple[str, dict[str, Any]]],
    ) -> None:
        room.version += 1
        for type_, payload in events:
            self._log(room, type_, payload, actor)
        update_payload = snapshots.queue_update_payload(room, self.catalogue, self.clock, reason)
        self._broadcast(room, Ev.QUEUE_UPDATE, update_payload)

    def _broadcast_now_playing(self, room: RoomState) -> None:
        payload = snapshots.now_playing_payload(room, self.clock)
        if payload is not None:
            self._broadcast(room, Ev.NOWPLAYING, payload)

    async def attach(self, conn: Connection, info: ConnectInfo) -> RoomState:
        room = await self.registry.get_or_load(conn.lounge_id)
        if room is None:
            raise GatewayError("NOT_FOUND", "Lounge not found")
        wanted = [e.track_id for e in room.entries]
        if room.now is not None:
            wanted.append(room.now.track_id)
        await self.catalogue.get_many(wanted)
        await self.catalogue.ensure_all()
        replaced: Connection | None = None
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            now = self.clock.mono()
            participant = room.participants.get(info.user_id)
            is_new = participant is None
            if participant is None:
                participant = Participant(
                    info.user_id, info.display_name, info.role, muted=info.muted
                )
                room.participants[info.user_id] = participant
            else:
                participant.role = info.role
                participant.display_name = info.display_name
            participant.leave_deadline = None
            previous = participant.sessions.get(conn.session_id)
            if previous is not None and previous.conn is not None:
                replaced = previous.conn
                self.manager.remove(replaced)
            session = SessionInfo(conn.session_id, conn, now, now)
            if previous is not None:
                session.seen_ids = previous.seen_ids
            participant.sessions[conn.session_id] = session

            snapshot = snapshots.snapshot_payload(room, self.catalogue, self.clock, info.user_id)
            self.manager.send(conn, self._msg(room, Ev.SNAPSHOT, snapshot))
            self.manager.add(conn)
            room.peak_connected = max(room.peak_connected, room.connected_count())
            if is_new:
                self._log(room, "join", {"participantCount": room.connected_count()}, info.user_id)
                self._presence(room, participant, "joined")
            self._step_host(room, now, effects, arrived=participant)
        if replaced is not None:
            await self.manager.close(replaced, CLOSE_REPLACED, "Replaced by a newer connection")
        for effect in effects:
            await effect()
        return room

    def _presence(self, room: RoomState, p: Participant, action: str) -> None:
        self._broadcast(
            room,
            Ev.PRESENCE,
            {
                "participantId": p.user_id,
                "displayName": p.display_name,
                "action": action,
                "participantCount": room.connected_count(),
                "connectionQuality": p.quality,
                "loungeRole": p.role,
                "muted": p.muted,
            },
        )

    async def detach(self, conn: Connection) -> None:
        room = self.registry.get_loaded(conn.lounge_id)
        self.manager.remove(conn)
        conn.closing = True
        if conn.writer is not None:
            conn.writer.cancel()
        if room is None:
            return
        async with hold_lock(room.lock, room.lounge_id):
            participant = room.participants.get(conn.user_id)
            session = participant.sessions.get(conn.session_id) if participant else None
            if participant is None or session is None or session.conn is not conn:
                return
            session.conn = None
            now = self.clock.mono()
            if not participant.connected:
                participant.leave_deadline = now + SESSION_HOLD_SECONDS
                if participant.user_id == room.host_id and room.host_state == "connected":
                    self._host_gone(room, now)

    def _expire_sessions(self, room: RoomState, now: float) -> None:
        for user_id, p in list(room.participants.items()):
            if p.connected or p.leave_deadline is None or now < p.leave_deadline:
                continue
            del room.participants[user_id]
            self._log(room, "leave", {"participantCount": room.connected_count()}, user_id)
            self._presence(room, p, "left")

    def _step_connection_quality(self, room: RoomState, now: float) -> None:
        for p in room.participants.values():
            before = p.quality
            for s in p.sessions.values():
                if s.conn is not None and now - s.last_ping_mono > LOST_AFTER_SECONDS:
                    s.quality = "lost"
            if p.connected and p.quality != before:
                self._presence(room, p, "quality")

    def _host_gone(self, room: RoomState, now: float) -> None:
        room.host_state = "host_disconnected"
        room.host_deadline = now + self.settings.host_grace_seconds
        room.hold = [e.entry_id for e in room.ordered_entries()]
        self._log(room, "hostStatus", {"state": "host_disconnected"}, room.host_id)
        self._broadcast(room, Ev.HOST_STATUS, snapshots.host_payload(room, self.clock))

    def _step_host(
        self,
        room: RoomState,
        now: float,
        effects: list[Effect],
        arrived: Participant | None = None,
    ) -> None:
        returning = arrived is not None and arrived.user_id == room.host_id
        if returning and room.host_state != "connected":
            self._host_back(room, effects)
            return
        if room.host_state == "host_disconnected" and room.host_deadline is not None:
            if now >= room.host_deadline and not self._promote_co_dj(room, effects):
                room.host_state = "frozen"
                room.host_deadline = None
                self._log(room, "hostStatus", {"state": "frozen"}, room.host_id)
                self._broadcast(room, Ev.HOST_STATUS, snapshots.host_payload(room, self.clock))
        elif room.host_state == "frozen":
            self._promote_co_dj(room, effects)

    def _host_back(self, room: RoomState, effects: list[Effect]) -> None:
        room.host_state = "connected"
        room.host_deadline = None
        self._log(room, "hostStatus", {"state": "connected"}, room.host_id)
        self._broadcast(room, Ev.HOST_STATUS, snapshots.host_payload(room, self.clock))
        self._unfreeze(room, effects)

    def _unfreeze(self, room: RoomState, effects: list[Effect]) -> None:
        if room.hold is None:
            return
        room.hold = None
        self._commit(room, "unfreeze", None, [])
        self._after_queue_change(room, effects, redecide=True)

    def _promote_co_dj(self, room: RoomState, effects: list[Effect]) -> bool:
        candidates = [p for p in room.participants.values() if p.connected and p.role == "co_dj"]
        if not candidates:
            return False
        chosen = min(candidates, key=lambda p: (p.connected_since, p.user_id))
        old_host = room.host_id
        chosen.role = "host"
        if old_host and old_host in room.participants:
            room.participants[old_host].role = "co_dj"
        room.host_id = chosen.user_id
        room.host_state = "connected"
        room.host_deadline = None
        self._log(room, "hostStatus", {"state": "promoted", "newHostId": chosen.user_id}, old_host)
        payload = snapshots.host_payload(room, self.clock)
        payload.update(state="promoted", newHostId=chosen.user_id)
        self._broadcast(room, Ev.HOST_STATUS, payload)
        self._presence(room, chosen, "role")
        lounge_id, new_id, former = room.lounge_id, chosen.user_id, old_host

        async def persist() -> None:
            await self._persist_host(lounge_id, new_id, former)

        effects.append(persist)
        self._unfreeze(room, effects)
        return True

    async def _persist_host(self, lounge_id: str, new_host: str, old_host: str | None) -> None:
        assert_no_lock("database write")
        try:
            async with self.sessionmaker() as session, session.begin():
                if old_host:
                    await session.execute(
                        update(LoungeParticipant)
                        .where(
                            LoungeParticipant.lounge_id == lounge_id,
                            LoungeParticipant.user_id == uuid.UUID(old_host),
                        )
                        .values(lounge_role="co_dj")
                    )
                await session.execute(
                    update(LoungeParticipant)
                    .where(
                        LoungeParticipant.lounge_id == lounge_id,
                        LoungeParticipant.user_id == uuid.UUID(new_host),
                    )
                    .values(lounge_role="host")
                )
                await session.execute(
                    update(DjLounge)
                    .where(DjLounge.id == lounge_id)
                    .values(host_user_id=uuid.UUID(new_host))
                )
        except Exception as exc:
            log.error("host_persist_failed", lounge_id=lounge_id, error=type(exc).__name__)

    def _after_queue_change(
        self, room: RoomState, effects: list[Effect], *, redecide: bool
    ) -> None:
        if room.now is None or room.status != "live":
            return
        if room.now.phase == "awaiting_selection":
            decision = self._decide(room)
            if decision.choice.found:
                self._start_next(room, decision)
            return
        if room.now.phase == "outro" and (
            redecide or room.decision is None or not room.decision.choice.found
        ):
            excluded = room.decision.excluded if room.decision else frozenset()
            self._after_decision(room, self._decide(room, excluded), effects)

    def _send_error(self, conn: Connection, cid: str | None, code: str, message: str) -> None:
        payload = {"clientMsgId": cid, "code": code, "message": message}
        self.manager.send(conn, encode(Ev.ERROR, conn.lounge_id, payload, self._wall()))

    def _send_ack(self, conn: Connection, cid: str | None, **extra: Any) -> None:
        if cid is None:
            return
        payload = {"clientMsgId": cid, **extra}
        self.manager.send(conn, encode(Ev.ACK, conn.lounge_id, payload, self._wall()))

    async def handle_message(self, conn: Connection, raw: str) -> None:
        cid: str | None = None
        try:
            envelope, payload = parse_message(raw)
            cid = envelope.clientMsgId
            event = envelope.event
            room = self.registry.get_loaded(conn.lounge_id)
            participant = room.participants.get(conn.user_id) if room else None
            if room is None or participant is None:
                raise GatewayError("FORBIDDEN", "You are not in this lounge")
            if event not in TOKEN_EXEMPT and self._wall() >= conn.token_exp_ms:
                raise GatewayError("TOKEN_EXPIRED", "Send lounge.auth.refresh, then retry")
            if not has_at_least(participant.role, EVENT_PERMISSIONS[event]):
                raise GatewayError("FORBIDDEN", "You do not have permission for that")
            session = participant.sessions.get(conn.session_id)
            if cid is not None and session is not None and cid in session.seen_ids:
                self._send_ack(conn, cid, duplicate=True)
                return
            if event in QUEUE_CHANGING and room.frozen:
                raise GatewayError("ROOM_FROZEN", "The host is away; queue changes are paused")
            extra = await self._dispatch(conn, room, participant, event, payload)
            if cid is not None and session is not None:
                session.seen_ids.append(cid)
            self._send_ack(conn, cid, **(extra or {}))
        except BadMessage as bad:
            self._send_error(conn, bad.client_msg_id, bad.code, bad.message)
        except (GatewayError, qsm.QueueError) as err:
            self._send_error(conn, cid, err.code, err.message)
        except Exception:
            log.exception("handler_failed", lounge_id=conn.lounge_id)
            self._send_error(conn, cid, "INTERNAL", "Something went wrong")

    async def _dispatch(
        self, conn: Connection, room: RoomState, p: Participant, event: str, payload: Any
    ) -> dict[str, Any] | None:
        if event == Ev.PING:
            return self._ping(conn, room, p, payload)
        if event == Ev.AUTH_REFRESH:
            return self._refresh_token(conn, payload)
        if event == Ev.QUEUE_VOTE:
            return await self._vote(room, p, payload)
        if event == Ev.QUEUE_ADD:
            return await self._add(room, p, payload)
        if event == Ev.QUEUE_PROMOTE:
            return await self._promote(room, p, payload)
        if event == Ev.QUEUE_REMOVE:
            return await self._remove(room, p, payload)
        raise GatewayError("UNKNOWN_EVENT", "Unknown event")

    def _ping(
        self, conn: Connection, room: RoomState, p: Participant, payload: PingPayload
    ) -> dict[str, Any]:
        session = p.sessions.get(conn.session_id)
        if session is not None:
            before = p.quality
            session.last_ping_mono = self.clock.mono()
            if payload.rttMs is not None:
                session.rtt_ms = payload.rttMs
                session.quality = quality_for(payload.rttMs)
            elif session.quality == "lost":
                session.quality = "good"
            if p.quality != before:
                self._presence(room, p, "quality")
        pong = {"clientSentAt": payload.clientSentAt, "serverReceivedAt": self._wall()}
        self.manager.send(conn, encode(Ev.PONG, conn.lounge_id, pong, self._wall()))
        return {}

    def _refresh_token(self, conn: Connection, payload: AuthRefreshPayload) -> dict[str, Any]:
        try:
            claims = decode_access_token(self.settings, payload.accessToken)
        except AppError as exc:
            raise GatewayError("UNAUTHENTICATED", exc.message) from exc
        if str(claims.user_id) != conn.user_id:
            raise GatewayError("FORBIDDEN", "That token belongs to someone else")
        conn.token_exp_ms = int(claims.expires_at.timestamp() * 1000)
        return {}

    async def _vote(self, room: RoomState, p: Participant, payload: EntryPayload) -> dict[str, Any]:
        wait = self.vote_limiter.hit(p.user_id)
        if wait:
            raise GatewayError("RATE_LIMITED", f"Too many votes. Try again in {wait} seconds")
        async with hold_lock(room.lock, room.lounge_id):
            entry = qsm.find(room.entries, payload.entryId)
            room.entries, on = qsm.toggle_vote(room.entries, payload.entryId, p.user_id)
            room.touch(qsm.find(room.entries, payload.entryId))
            self._commit(
                room,
                "vote",
                p.user_id,
                [("vote", {"entryId": entry.entry_id, "trackId": entry.track_id, "on": on})],
            )
        return {"voted": on}

    async def _add(self, room: RoomState, p: Participant, payload: AddPayload) -> dict[str, Any]:
        info = await self.catalogue.get(payload.trackId)
        if info is None:
            raise GatewayError("INVALID_PAYLOAD", "trackId: unknown track")
        effects: list[Effect] = []
        entry_id = self.new_id()
        async with hold_lock(room.lock, room.lounge_id):
            if room.frozen:
                raise GatewayError("ROOM_FROZEN", "The host is away; queue changes are paused")
            room.entries = qsm.add(
                room.entries, entry_id=entry_id, track_id=payload.trackId, added_by=p.user_id
            )
            room.touch(qsm.find(room.entries, entry_id))
            self._commit(
                room,
                "add",
                p.user_id,
                [("reorder", {"reason": "add", "trackId": payload.trackId, "entryId": entry_id})],
            )
            self._after_queue_change(room, effects, redecide=False)
        for effect in effects:
            await effect()
        return {"entryId": entry_id}

    async def _promote(
        self, room: RoomState, p: Participant, payload: EntryPayload
    ) -> dict[str, Any]:
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            entry = qsm.find(room.entries, payload.entryId)
            previously_pinned = [e.entry_id for e in room.entries if e.pinned]
            room.entries = qsm.promote(room.entries, payload.entryId)
            for e in room.entries:
                if e.entry_id == payload.entryId or e.entry_id in previously_pinned:
                    room.touch(e)
            self._commit(
                room,
                "promote",
                p.user_id,
                [("reorder", {"reason": "promote", "trackId": entry.track_id})],
            )
            self._after_queue_change(room, effects, redecide=True)
        for effect in effects:
            await effect()
        return {}

    async def _remove(
        self, room: RoomState, p: Participant, payload: EntryPayload
    ) -> dict[str, Any]:
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            entry = qsm.find(room.entries, payload.entryId)
            room.entries = qsm.remove(room.entries, payload.entryId)
            room.retire(entry, "removed")
            if room.battle_winner == entry.entry_id:
                room.battle_winner = None
            self._commit(
                room,
                "remove",
                p.user_id,
                [("reorder", {"reason": "remove", "trackId": entry.track_id})],
            )
            chosen = room.decision.choice.entry_id if room.decision else None
            self._after_queue_change(room, effects, redecide=chosen == entry.entry_id)
        for effect in effects:
            await effect()
        return {}

    async def queue_snapshot(self, lounge_id: str) -> dict[str, Any]:
        room = await self.registry.get_or_load(lounge_id)
        if room is None:
            raise GatewayError("NOT_FOUND", "Lounge not found")
        wanted = [e.track_id for e in room.entries]
        if room.now is not None:
            wanted.append(room.now.track_id)
        await self.catalogue.get_many(wanted)
        async with hold_lock(room.lock, room.lounge_id):
            return snapshots.queue_update_payload(room, self.catalogue, self.clock, "sync")

    async def _cancel_tasks(self, room: RoomState) -> None:
        tasks = [t for t in (room.tick_task, *room.tasks) if t is not None and not t.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def restore_live_rooms(self) -> int:
        assert_no_lock("database read")
        async with self.sessionmaker() as session:
            rows = (
                await session.execute(
                    select(DjLounge.id, DjLounge.current_track_id).where(DjLounge.status == "live")
                )
            ).all()
        restored = 0
        for lounge_id, track_id in rows:
            room = await self.registry.get_or_load(lounge_id)
            if room is None or track_id is None:
                continue
            info = await self.catalogue.get(track_id)
            if info is None:
                continue
            await self.catalogue.ensure_all()
            await self.catalogue.get_many([e.track_id for e in room.entries])
            async with hold_lock(room.lock, room.lounge_id):
                room.status = "live"
                self._begin_track(room, info.facts.id, info.duration_seconds)
                room.version += 1
            self.start_tick(room)
            restored += 1
        return restored

    async def shutdown(self) -> None:
        for room in self.registry.rooms():
            await self._cancel_tasks(room)
        await self.writer.stop()

    def stats(self) -> dict[str, Any]:
        age = None
        if self.last_tick_mono is not None:
            age = int((self.clock.mono() - self.last_tick_mono) * 1000)
        return {
            "status": "ok",
            "activeRooms": len(self.registry.rooms()),
            "sockets": self.manager.socket_count(),
            "lastTickAgeMs": age,
            "eventBufferDepth": self.writer.depth,
            "slowClosed": self.manager.slow_closed,
        }


class _WriterSource:
    def __init__(self, registry: RoomRegistry) -> None:
        self._registry = registry

    def take_dirty(self) -> list[Any]:
        taken = []
        for room in self._registry.rooms():
            rows = room.take_dirty()
            if rows is not None:
                taken.append(rows)
        return taken

    def restore_dirty(self, dirty: list[Any]) -> None:
        for group in dirty:
            room = self._registry.get_loaded(group.lounge_id)
            if room is not None:
                room.restore_dirty(group)
