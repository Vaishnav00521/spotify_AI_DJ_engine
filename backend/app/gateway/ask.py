from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from app.ai_dj import qa
from app.auth.ratelimit import SlidingWindowLimiter
from app.gateway.events import AskPayload, Ev
from app.gateway.locking import hold_lock
from app.gateway.room_state import Participant, RoomState

if TYPE_CHECKING:
    from app.gateway.service import GatewayService

ASK_LIMIT = (5, 60.0)
CONTEXT_TRACKS = 4


class Ask:
    def __init__(self, gw: GatewayService) -> None:
        self.gw = gw
        self.limiter = SlidingWindowLimiter(
            *ASK_LIMIT, clock=gw.clock.mono, enabled=gw.settings.rate_limit_enabled
        )
        self._index: qa.NoteIndex | None = None
        self._index_version = -1

    @staticmethod
    def _error(code: str, message: str) -> Exception:
        from app.gateway.service import GatewayError

        return GatewayError(code, message)

    async def _note_index(self) -> qa.NoteIndex:
        catalogue = self.gw.catalogue
        await catalogue.ensure_all()
        if self._index is None or self._index_version != catalogue.version:
            infos = catalogue.infos()
            version = catalogue.version

            def build() -> qa.NoteIndex:
                notes: list[qa.QaNote] = []
                for info in infos:
                    timeline = [(n.id, n.text) for n in info.notes]
                    notes += qa.notes_for_track(info.facts, info.bio, timeline)
                return qa.NoteIndex(notes)

            self._index = await asyncio.to_thread(build)
            self._index_version = version
        return self._index

    async def ws(self, room: RoomState, p: Participant, payload: AskPayload) -> dict[str, Any]:
        out = await self.ask(room, p.user_id, p.display_name, payload.question, muted=p.muted)
        return {"questionId": out["questionId"]}

    async def ask(
        self,
        room: RoomState,
        user_id: str,
        display_name: str,
        raw_question: str,
        *,
        muted: bool = False,
    ) -> dict[str, Any]:
        if muted:
            raise self._error("MUTED", "The host has muted you in this lounge")
        question = qa.clean_question(raw_question)
        if not question:
            raise self._error("INVALID_PAYLOAD", "question: cannot be empty")
        wait = self.limiter.hit(user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Too many questions. Try again in {wait} seconds")

        index = await self._note_index()
        context = list(dict.fromkeys(reversed(room.history[-CONTEXT_TRACKS:])))
        retrieved = [n for n, _ in qa.retrieve(index, question, context)]
        answer = await qa.answer_question(
            question,
            retrieved,
            self.gw.llm_for(room.lounge_id),
            model=self.gw.settings.llm_model_name,
            timeout_seconds=self.gw.settings.llm_timeout_seconds,
        )
        question_id = self.gw.new_id()
        async with hold_lock(room.lock, room.lounge_id):
            message = self.gw.social.add_chat_message(
                room,
                message_id=question_id,
                user_id=None,
                display_name="AI DJ",
                body=answer.text,
                msg_type="ai_answer",
                sources=answer.source_events,
                broadcast=False,
                extra={
                    "question": question,
                    "askedBy": user_id,
                    "askedByName": display_name,
                    "confidence": answer.confidence,
                    "generator": answer.generator,
                },
            )
            out = {
                "questionId": question_id,
                "question": question,
                "askedBy": user_id,
                "askedByName": display_name,
                "answer": answer.text,
                "confidence": answer.confidence,
                "sourceEvents": list(answer.source_events),
                "generator": answer.generator,
                "latencyMs": answer.latency_ms,
                "ts": message["sentAt"],
            }
            self.gw._broadcast(room, Ev.AI_ANSWER, out)
            self.gw._log(
                room,
                "aiQuestion",
                {
                    "questionId": question_id,
                    "confidence": answer.confidence,
                    "generator": answer.generator,
                    "sourceEvents": list(answer.source_events),
                    "fallbackReason": answer.fallback_reason,
                },
                user_id,
            )
            room.questions_asked += 1
        return out
