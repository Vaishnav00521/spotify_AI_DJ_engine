from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_MESSAGE_BYTES = 16 * 1024


class Ev:
    PING = "lounge.sync.ping"
    AUTH_REFRESH = "lounge.auth.refresh"
    QUEUE_VOTE = "lounge.queue.vote"
    QUEUE_ADD = "lounge.queue.add"
    QUEUE_PROMOTE = "lounge.queue.promote"
    QUEUE_REMOVE = "lounge.queue.remove"
    SEGUE_APPROVE = "lounge.segue.approve"
    SEGUE_REJECT = "lounge.segue.reject"
    CHAT_SEND = "lounge.chat.send"
    CHAT_TYPING = "lounge.chat.typing"
    CHAT_REACT = "lounge.chat.react"
    ENERGY_VOTE = "lounge.energy.vote"
    TRACK_LIKE = "lounge.track.like"
    CLASH_SUBMIT = "lounge.soundclash.submit"
    CLASH_VOTE = "lounge.soundclash.vote"
    CLASH_OPEN = "lounge.soundclash.open"
    CLASH_FORCE = "lounge.soundclash.force_resolve"
    CLASH_TIEBREAK = "lounge.soundclash.tiebreak"
    AI_ASK = "lounge.ai.ask"
    MOD_MUTE = "lounge.mod.mute"
    MOD_REMOVE = "lounge.mod.remove"
    MOD_LOCK = "lounge.mod.lock"
    MOD_TRANSFER = "lounge.mod.transfer_host"
    MOD_SET_CODJ = "lounge.mod.set_co_dj"
    SNAPSHOT = "lounge.state.snapshot"
    QUEUE_UPDATE = "lounge.queue.update"
    NOWPLAYING = "lounge.nowplaying.update"
    PRESENCE = "lounge.presence.update"
    SEGUE_PENDING = "lounge.segue.pending"
    DJ_ANNOUNCEMENT = "lounge.ai.dj_announcement"
    HOST_STATUS = "lounge.host.status"
    SETTINGS = "lounge.settings.update"
    SYSTEM = "lounge.system.message"
    CHAT_MESSAGE = "lounge.chat.message"
    CHAT_TYPING_OUT = "lounge.chat.typing"
    CHAT_REACTION = "lounge.chat.reaction"
    SENTIMENT = "lounge.sentiment.score"
    CLASH_PENDING = "lounge.soundclash.pending"
    CLASH_OPENED = "lounge.soundclash.open"
    CLASH_TALLY = "lounge.soundclash.tally"
    CLASH_TIE = "lounge.soundclash.tie"
    CLASH_RESOLVED = "lounge.soundclash.resolved"
    AI_ANSWER = "lounge.ai.answer"
    ACK = "lounge.ack"
    ERROR = "lounge.error"
    PONG = "lounge.sync.pong"


EVENT_PERMISSIONS: dict[str, str] = {
    Ev.PING: "listener",
    Ev.AUTH_REFRESH: "listener",
    Ev.QUEUE_VOTE: "listener",
    Ev.QUEUE_ADD: "co_dj",
    Ev.QUEUE_PROMOTE: "co_dj",
    Ev.QUEUE_REMOVE: "co_dj",
    Ev.SEGUE_APPROVE: "co_dj",
    Ev.SEGUE_REJECT: "co_dj",
    Ev.CHAT_SEND: "listener",
    Ev.CHAT_TYPING: "listener",
    Ev.CHAT_REACT: "listener",
    Ev.ENERGY_VOTE: "listener",
    Ev.TRACK_LIKE: "listener",
    Ev.CLASH_SUBMIT: "listener",
    Ev.CLASH_VOTE: "listener",
    Ev.CLASH_OPEN: "co_dj",
    Ev.CLASH_FORCE: "co_dj",
    Ev.CLASH_TIEBREAK: "host",
    Ev.AI_ASK: "listener",
    Ev.MOD_MUTE: "host",
    Ev.MOD_REMOVE: "host",
    Ev.MOD_LOCK: "host",
    Ev.MOD_TRANSFER: "host",
    Ev.MOD_SET_CODJ: "host",
}

QUEUE_CHANGING = {
    Ev.QUEUE_ADD,
    Ev.QUEUE_PROMOTE,
    Ev.QUEUE_REMOVE,
    Ev.SEGUE_APPROVE,
    Ev.SEGUE_REJECT,
    Ev.CLASH_OPEN,
    Ev.CLASH_FORCE,
    Ev.CLASH_TIEBREAK,
}

TOKEN_EXEMPT = {Ev.AUTH_REFRESH, Ev.PING}


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class PingPayload(_Payload):
    clientSentAt: int = Field(ge=0)  # noqa: N815
    rttMs: int | None = Field(default=None, ge=0, le=600_000)  # noqa: N815


class AuthRefreshPayload(_Payload):
    accessToken: str = Field(min_length=10, max_length=4096)  # noqa: N815


class EntryPayload(_Payload):
    entryId: str = Field(min_length=1, max_length=64)  # noqa: N815


class AddPayload(_Payload):
    trackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815


class SeguePayload(_Payload):
    selectedTrackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815


class ChatSendPayload(_Payload):
    body: str = Field(min_length=1, max_length=2000)


class TypingPayload(_Payload):
    isTyping: bool  # noqa: N815


class ReactPayload(_Payload):
    messageId: str = Field(min_length=1, max_length=64)  # noqa: N815
    emoji: str = Field(min_length=1, max_length=8)


class EnergyPayload(_Payload):
    direction: Literal["up", "down"]


class LikePayload(_Payload):
    trackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815
    liked: bool


class ClashSubmitPayload(_Payload):
    trackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815


class ClashVotePayload(_Payload):
    battleId: str = Field(min_length=1, max_length=64)  # noqa: N815
    trackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815


class ClashOpenPayload(_Payload):
    durationSeconds: int = Field(default=45, ge=15, le=300)  # noqa: N815


class BattlePayload(_Payload):
    battleId: str = Field(min_length=1, max_length=64)  # noqa: N815


class TiebreakPayload(BattlePayload):
    trackId: str = Field(pattern=r"^t_\d{1,12}$")  # noqa: N815


class AskPayload(_Payload):
    question: str = Field(min_length=1, max_length=1000)


class UserPayload(_Payload):
    userId: str = Field(min_length=1, max_length=64)  # noqa: N815


class MutePayload(UserPayload):
    muted: bool


class LockPayload(_Payload):
    locked: bool


class CoDjPayload(UserPayload):
    isCoDj: bool  # noqa: N815


PAYLOADS: dict[str, type[_Payload]] = {
    Ev.CHAT_SEND: ChatSendPayload,
    Ev.CHAT_TYPING: TypingPayload,
    Ev.CHAT_REACT: ReactPayload,
    Ev.ENERGY_VOTE: EnergyPayload,
    Ev.TRACK_LIKE: LikePayload,
    Ev.CLASH_SUBMIT: ClashSubmitPayload,
    Ev.CLASH_VOTE: ClashVotePayload,
    Ev.CLASH_OPEN: ClashOpenPayload,
    Ev.CLASH_FORCE: BattlePayload,
    Ev.CLASH_TIEBREAK: TiebreakPayload,
    Ev.AI_ASK: AskPayload,
    Ev.MOD_MUTE: MutePayload,
    Ev.MOD_REMOVE: UserPayload,
    Ev.MOD_LOCK: LockPayload,
    Ev.MOD_TRANSFER: UserPayload,
    Ev.MOD_SET_CODJ: CoDjPayload,
    Ev.PING: PingPayload,
    Ev.AUTH_REFRESH: AuthRefreshPayload,
    Ev.QUEUE_VOTE: EntryPayload,
    Ev.QUEUE_ADD: AddPayload,
    Ev.QUEUE_PROMOTE: EntryPayload,
    Ev.QUEUE_REMOVE: EntryPayload,
    Ev.SEGUE_APPROVE: SeguePayload,
    Ev.SEGUE_REJECT: SeguePayload,
}


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: str = Field(min_length=1, max_length=64)
    loungeId: str | None = Field(default=None, max_length=32)  # noqa: N815
    payload: dict[str, Any] = Field(default_factory=dict)
    ts: int | None = None
    clientMsgId: str | None = Field(default=None, max_length=64)  # noqa: N815


class BadMessage(Exception):
    def __init__(self, code: str, message: str, client_msg_id: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.client_msg_id = client_msg_id


def parse_message(raw: str) -> tuple[Envelope, _Payload]:
    if len(raw.encode("utf-8", errors="replace")) > MAX_MESSAGE_BYTES:
        raise BadMessage("INVALID_PAYLOAD", "Message is too large")
    try:
        data = json.loads(raw)
        envelope = Envelope.model_validate(data)
    except (ValueError, ValidationError, RecursionError) as exc:
        raise BadMessage("INVALID_PAYLOAD", "Message is not a valid envelope") from exc
    cid = envelope.clientMsgId
    if envelope.event not in EVENT_PERMISSIONS or envelope.event not in PAYLOADS:
        raise BadMessage("UNKNOWN_EVENT", "Unknown event", cid)
    try:
        payload = PAYLOADS[envelope.event].model_validate(envelope.payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "payload"
        raise BadMessage("INVALID_PAYLOAD", f"{where}: {first['msg']}", cid) from exc
    return envelope, payload


def encode(event: str, lounge_id: str, payload: dict[str, Any], ts: int) -> str:
    return json.dumps(
        {"event": event, "loungeId": lounge_id, "payload": payload, "ts": ts},
        separators=(",", ":"),
        ensure_ascii=False,
    )
