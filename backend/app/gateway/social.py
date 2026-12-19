from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import update

from app.ai_dj.sentiment import score_sentiment
from app.auth.ratelimit import SlidingWindowLimiter
from app.db.models import DjLounge, LoungeParticipant
from app.gateway import snapshots
from app.gateway.connection_manager import Connection
from app.gateway.events import (
    ChatSendPayload,
    CoDjPayload,
    EnergyPayload,
    Ev,
    LikePayload,
    LockPayload,
    MutePayload,
    ReactPayload,
    TypingPayload,
    UserPayload,
    encode,
)
from app.gateway.locking import assert_no_lock, hold_lock
from app.gateway.room_state import Participant, RoomState
from app.persistence.batch_writer import ChatRow, InteractionRow
from app.security.sanitize import sanitize_line

if TYPE_CHECKING:
    from app.gateway.service import Effect, GatewayService

CHAT_LIMIT = (5, 5.0)
REACT_LIMIT = (10, 5.0)
TYPING_LIMIT = (5, 5.0)
MAX_CHAT_CHARS = 500
SENTIMENT_EVERY_SECONDS = 2.0
SENTIMENT_LOG_EVERY_SECONDS = 10.0
MIN_LISTEN_SECONDS = 5.0
COMPLETED_FRACTION = 0.8
LISTEN_STEP_CAP = 5.0
REACTIONS = ("🔥", "❤️", "👏", "😂", "😮", "😴", "👎", "🎶")
CLOSE_REMOVED = 4403


class Social:
    def __init__(self, gw: GatewayService) -> None:
        self.gw = gw
        on = gw.settings.rate_limit_enabled
        self.chat_limiter = SlidingWindowLimiter(*CHAT_LIMIT, clock=gw.clock.mono, enabled=on)
        self.react_limiter = SlidingWindowLimiter(*REACT_LIMIT, clock=gw.clock.mono, enabled=on)
        self.typing_limiter = SlidingWindowLimiter(*TYPING_LIMIT, clock=gw.clock.mono, enabled=on)

    @staticmethod
    def _error(code: str, message: str) -> Exception:
        from app.gateway.service import GatewayError

        return GatewayError(code, message)

    def _require_voice(self, p: Participant) -> None:
        if p.muted:
            raise self._error("MUTED", "The host has muted you in this lounge")

    def _ts_seconds(self, room: RoomState) -> int | None:
        if not room.session_start_ms:
            return None
        return max(0, (self.gw._wall() - room.session_start_ms) // 1000)

    def add_chat_message(
        self,
        room: RoomState,
        *,
        message_id: str,
        user_id: str | None,
        display_name: str | None,
        body: str,
        msg_type: str = "chat",
        bucket: str | None = None,
        compound: float | None = None,
        sources: tuple[str, ...] = (),
        extra: dict[str, Any] | None = None,
        broadcast: bool = True,
    ) -> dict[str, Any]:
        if len(room.chat) == room.chat.maxlen:
            dropped = room.chat[0]["messageId"]
            room.reactions.pop(dropped, None)
        message: dict[str, Any] = {
            "messageId": message_id,
            "type": msg_type,
            "userId": user_id,
            "displayName": display_name,
            "body": body,
            "sentimentBucket": bucket,
            "tsSeconds": self._ts_seconds(room),
            "sentAt": self.gw._wall(),
            **(extra or {}),
        }
        if sources:
            message["sourceEvents"] = list(sources)
        room.chat.append(message)
        if broadcast:
            self.gw._broadcast(room, Ev.CHAT_MESSAGE, {**message, "reactions": {}})
        self.gw.writer.append_chat(
            ChatRow(
                uuid.UUID(message_id),
                room.lounge_id,
                user_id,
                msg_type,
                body,
                compound,
                bucket,
                sources or None,
                message["tsSeconds"],
                message["sentAt"],
            )
        )
        return message

    async def chat_send(
        self, room: RoomState, p: Participant, payload: ChatSendPayload
    ) -> dict[str, Any]:
        self._require_voice(p)
        body = sanitize_line(payload.body)[:MAX_CHAT_CHARS]
        if not body:
            raise self._error("INVALID_PAYLOAD", "body: message is empty")
        wait = self.chat_limiter.hit(p.user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Slow down. Try again in {wait} seconds")
        scored = score_sentiment(body)
        message_id = self.gw.new_id()
        async with hold_lock(room.lock, room.lounge_id):
            if p.muted:
                raise self._error("MUTED", "The host has muted you in this lounge")
            room.sentiment_window.add(self.gw.clock.mono(), scored.compound, user_id=p.user_id)
            self.add_chat_message(
                room,
                message_id=message_id,
                user_id=p.user_id,
                display_name=p.display_name,
                body=body,
                bucket=scored.bucket,
                compound=scored.compound,
            )
            self.gw._log(
                room, "chat", {"messageId": message_id, "bucket": scored.bucket}, p.user_id
            )
        return {"messageId": message_id}

    def chat_typing(
        self, conn: Connection, room: RoomState, p: Participant, payload: TypingPayload
    ) -> dict[str, Any]:
        if p.muted or self.typing_limiter.hit(p.user_id):
            return {}
        message = encode(
            Ev.CHAT_TYPING_OUT,
            room.lounge_id,
            {"userId": p.user_id, "displayName": p.display_name, "isTyping": payload.isTyping},
            self.gw._wall(),
        )
        self.gw.manager.broadcast(room.lounge_id, message, exclude=conn)
        return {}

    async def chat_react(
        self, room: RoomState, p: Participant, payload: ReactPayload
    ) -> dict[str, Any]:
        self._require_voice(p)
        if payload.emoji not in REACTIONS:
            raise self._error("INVALID_PAYLOAD", "emoji: not an available reaction")
        wait = self.react_limiter.hit(p.user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Slow down. Try again in {wait} seconds")
        async with hold_lock(room.lock, room.lounge_id):
            if not any(m["messageId"] == payload.messageId for m in room.chat):
                raise self._error("NOT_FOUND", "That message is no longer available")
            users = room.reactions.setdefault(payload.messageId, {}).setdefault(
                payload.emoji, set()
            )
            on = p.user_id not in users
            if on:
                users.add(p.user_id)
                room.sentiment_window.add(
                    self.gw.clock.mono(),
                    score_sentiment(payload.emoji).compound,
                    reaction=True,
                    user_id=p.user_id,
                )
            else:
                users.discard(p.user_id)
            self.gw._broadcast(
                room,
                Ev.CHAT_REACTION,
                {
                    "messageId": payload.messageId,
                    "emoji": payload.emoji,
                    "count": len(users),
                    "userId": p.user_id,
                    "on": on,
                },
            )
            self.gw._log(
                room,
                "reaction",
                {"messageId": payload.messageId, "emoji": payload.emoji, "on": on},
                p.user_id,
            )
        return {"on": on}

    async def energy_vote(
        self, room: RoomState, p: Participant, payload: EnergyPayload
    ) -> dict[str, Any]:
        self._require_voice(p)
        wait = self.react_limiter.hit(p.user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Slow down. Try again in {wait} seconds")
        async with hold_lock(room.lock, room.lounge_id):
            now = self.gw.clock.mono()
            same = room.sentiment_window.energy_of(p.user_id) == payload.direction
            direction = 0 if same else (1 if payload.direction == "up" else -1)
            room.sentiment_window.energy_vote(now, p.user_id, direction)
            self.gw._log(
                room,
                "energyVote",
                {"direction": None if same else payload.direction},
                p.user_id,
            )
            room.last_sentiment_mono = -1e9
            mine = room.sentiment_window.energy_of(p.user_id)
        return {"energyVote": mine}

    async def track_like(
        self, room: RoomState, p: Participant, payload: LikePayload
    ) -> dict[str, Any]:
        async with hold_lock(room.lock, room.lounge_id):
            if room.now is None or room.now.track_id != payload.trackId:
                raise self._error("STALE", "That track is no longer playing")
            users = room.likes.setdefault(payload.trackId, set())
            if payload.liked:
                users.add(p.user_id)
            else:
                users.discard(p.user_id)
        return {"liked": payload.liked}

    def step_sentiment(self, room: RoomState, now: float) -> None:
        if now - room.last_sentiment_mono < SENTIMENT_EVERY_SECONDS:
            return
        room.last_sentiment_mono = now
        current = room.sentiment_window.current(now)
        room.sentiment, room.trend = current.score, current.trend
        self.gw._broadcast(room, Ev.SENTIMENT, snapshots.sentiment_payload(room, self.gw.clock))
        if now - room.last_sentiment_log_mono >= SENTIMENT_LOG_EVERY_SECONDS:
            room.last_sentiment_log_mono = now
            self.gw._log(
                room,
                "sentimentTick",
                {
                    "score": round(current.score, 3),
                    "trend": round(current.trend, 3),
                    "sampleSize": current.sample_size,
                },
                None,
            )

    def step_listening(self, room: RoomState, now: float) -> None:
        last, room.last_listen_mono = room.last_listen_mono, now
        if last is None or room.now is None or room.now.phase == "awaiting_selection":
            return
        step = min(now - last, LISTEN_STEP_CAP)
        if step <= 0:
            return
        for p in room.participants.values():
            if p.connected:
                room.listened[p.user_id] = room.listened.get(p.user_id, 0.0) + step

    def capture_interactions(self, room: RoomState) -> None:
        if room.now is None:
            return
        track_id, duration = room.now.track_id, max(1, room.now.duration_seconds)
        present = {u: s for u, s in room.listened.items() if s >= MIN_LISTEN_SECONDS}
        liked = room.likes.get(track_id, set())
        for user_id, seconds in present.items():
            played = min(int(seconds), duration)
            self.gw.writer.append_interaction(
                InteractionRow(
                    uuid.uuid4(),
                    user_id,
                    track_id,
                    room.lounge_id,
                    played,
                    played / duration >= COMPLETED_FRACTION,
                    user_id in liked,
                    tuple(sorted(u for u in present if u != user_id)),
                )
            )

    @staticmethod
    def reset_track_counters(room: RoomState) -> None:
        room.listened = {}
        room.likes = {}

    async def _update_member(self, lounge_id: str, user_id: str, **values: Any) -> None:
        assert_no_lock("database write")
        async with self.gw.sessionmaker() as session, session.begin():
            await session.execute(
                update(LoungeParticipant)
                .where(
                    LoungeParticipant.lounge_id == lounge_id,
                    LoungeParticipant.user_id == uuid.UUID(user_id),
                )
                .values(**values)
            )

    def _target(self, room: RoomState, actor: Participant, user_id: str) -> Participant:
        target = room.participants.get(user_id)
        if target is None:
            raise self._error("NOT_FOUND", "That person is not in the lounge")
        if target.user_id == actor.user_id or target.role in ("host", "admin"):
            raise self._error("FORBIDDEN", "That action cannot be used on this person")
        return target

    def _moderation_log(
        self, room: RoomState, actor: Participant, action: str, target: str | None, **more: Any
    ) -> None:
        self.gw._log(
            room, "moderation", {"action": action, "targetUserId": target, **more}, actor.user_id
        )

    async def mod_mute(
        self, room: RoomState, actor: Participant, payload: MutePayload
    ) -> dict[str, Any]:
        self._target(room, actor, payload.userId)
        await self._update_member(room.lounge_id, payload.userId, muted=payload.muted)
        async with hold_lock(room.lock, room.lounge_id):
            target = self._target(room, actor, payload.userId)
            target.muted = payload.muted
            self._moderation_log(room, actor, "mute" if payload.muted else "unmute", target.user_id)
            self.gw._presence(room, target, "muted" if payload.muted else "unmuted")
        return {}

    async def mod_remove(
        self, room: RoomState, actor: Participant, payload: UserPayload
    ) -> dict[str, Any]:
        self._target(room, actor, payload.userId)
        await self._update_member(room.lounge_id, payload.userId, removed=True)
        async with hold_lock(room.lock, room.lounge_id):
            target = self._target(room, actor, payload.userId)
            conns = [s.conn for s in target.sessions.values() if s.conn is not None]
            del room.participants[target.user_id]
            room.challengers.pop(target.user_id, None)
            self._moderation_log(room, actor, "remove", target.user_id)
            self.gw._presence(room, target, "removed")
        for conn in conns:
            await self.gw.manager.close(conn, CLOSE_REMOVED, "You were removed from this lounge")
        return {}

    async def mod_lock(
        self, room: RoomState, actor: Participant, payload: LockPayload
    ) -> dict[str, Any]:
        assert_no_lock("database write")
        async with self.gw.sessionmaker() as session, session.begin():
            await session.execute(
                update(DjLounge).where(DjLounge.id == room.lounge_id).values(locked=payload.locked)
            )
        async with hold_lock(room.lock, room.lounge_id):
            room.settings.locked = payload.locked
            self._moderation_log(room, actor, "lock" if payload.locked else "unlock", None)
            self.gw._broadcast(room, Ev.SETTINGS, snapshots.settings_payload(room))
        return {}

    async def mod_set_co_dj(
        self, room: RoomState, actor: Participant, payload: CoDjPayload
    ) -> dict[str, Any]:
        self._target(room, actor, payload.userId)
        role = "co_dj" if payload.isCoDj else "listener"
        await self._update_member(room.lounge_id, payload.userId, lounge_role=role)
        async with hold_lock(room.lock, room.lounge_id):
            target = self._target(room, actor, payload.userId)
            target.role = role
            self._moderation_log(room, actor, "setCoDj", target.user_id, isCoDj=payload.isCoDj)
            self.gw._presence(room, target, "role")
        return {}

    async def mod_transfer_host(
        self, room: RoomState, actor: Participant, payload: UserPayload
    ) -> dict[str, Any]:
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            target = room.participants.get(payload.userId)
            if target is None or not target.connected:
                raise self._error("NOT_FOUND", "That person is not connected to the lounge")
            if target.user_id == room.host_id or target.role == "admin":
                raise self._error("FORBIDDEN", "That action cannot be used on this person")
            old_host = room.host_id
            target.role = "host"
            if old_host and old_host in room.participants:
                room.participants[old_host].role = "co_dj"
            room.host_id = target.user_id
            self._moderation_log(room, actor, "transferHost", target.user_id)
            payload_out = snapshots.host_payload(room, self.gw.clock)
            payload_out.update(state="promoted", newHostId=target.user_id)
            self.gw._broadcast(room, Ev.HOST_STATUS, payload_out)
            self.gw._presence(room, target, "role")
            if old_host and old_host in room.participants:
                self.gw._presence(room, room.participants[old_host], "role")
            lounge_id, new_host, former = room.lounge_id, target.user_id, old_host

            async def persist() -> None:
                await self.gw._persist_host(lounge_id, new_host, former)

            effects.append(persist)
        for effect in effects:
            await effect()
        return {}
