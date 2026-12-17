from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.ai_dj import soundclash as rules
from app.auth.ratelimit import SlidingWindowLimiter
from app.gateway import queue_state_machine as qsm
from app.gateway import snapshots
from app.gateway.events import (
    BattlePayload,
    ClashOpenPayload,
    ClashSubmitPayload,
    ClashVotePayload,
    Ev,
    TiebreakPayload,
)
from app.gateway.locking import hold_lock
from app.gateway.room_state import Battle, Challenger, Participant, RoomState
from app.persistence.batch_writer import BattleRecord

if TYPE_CHECKING:
    from app.gateway.service import Effect, GatewayService

SUBMIT_LIMIT = (5, 10.0)
TALLY_MIN_GAP_SECONDS = 0.25
AI_OPENS_AT = 2


class Clash:
    def __init__(self, gw: GatewayService) -> None:
        self.gw = gw
        self.submit_limiter = SlidingWindowLimiter(
            *SUBMIT_LIMIT, clock=gw.clock.mono, enabled=gw.settings.rate_limit_enabled
        )

    @staticmethod
    def _error(code: str, message: str) -> Exception:
        from app.gateway.service import GatewayError

        return GatewayError(code, message)

    def _require_enabled(self, room: RoomState) -> None:
        if not room.settings.soundclash_enabled:
            raise self._error("SOUNDCLASH_DISABLED", "Soundclash is turned off in this lounge")

    def _tolerance(self, room: RoomState) -> Decimal:
        return Decimal(room.settings.bpm_tolerance_pct)

    def _seconds_left(self, room: RoomState, now: float) -> float:
        assert room.now is not None
        return room.now.duration_seconds - (now - room.now.started_mono)

    async def submit(
        self, room: RoomState, p: Participant, payload: ClashSubmitPayload
    ) -> dict[str, Any]:
        self._require_enabled(room)
        if p.muted:
            raise self._error("MUTED", "The host has muted you in this lounge")
        wait = self.submit_limiter.hit(p.user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Slow down. Try again in {wait} seconds")
        info = await self.gw.catalogue.get(payload.trackId)
        if info is None:
            raise self._error("INVALID_PAYLOAD", "trackId: unknown track")
        async with hold_lock(room.lock, room.lounge_id):
            if room.battle is not None:
                raise self._error("BATTLE_ACTIVE", "A battle is already running")
            if room.now is None or room.status != "live":
                raise self._error("STALE", "Nothing is playing yet")
            current = self.gw._facts(room.now.track_id)
            if current is None:
                raise self._error("STALE", "Nothing is playing yet")
            if any(e.track_id == payload.trackId for e in room.ordered_entries()[:1]):
                raise self._error("ALREADY_QUEUED", "That track is already in the battle")
            if any(
                c.track_id == payload.trackId and c.user_id != p.user_id
                for c in room.challengers.values()
            ):
                raise self._error("ALREADY_QUEUED", "Someone already put that track forward")
            refusal = rules.eligibility(
                current,
                info.facts,
                tolerance_pct=self._tolerance(room),
                history=room.history,
                sentiment=Decimal(str(room.sentiment)),
            )
            if refusal is not None:
                raise self._error("SEGUE_INCOMPATIBLE", rules.refusal_text(refusal))
            room.challengers.pop(p.user_id, None)
            room.challengers[p.user_id] = Challenger(
                payload.trackId, p.user_id, p.display_name, self.gw.clock.mono()
            )
            self.gw._broadcast(
                room, Ev.CLASH_PENDING, {"challengers": snapshots.challengers_payload(room)}
            )
            if len(room.challengers) >= AI_OPENS_AT:
                try:
                    self._open_locked(room, "ai", None, rules.DEFAULT_SECONDS)
                except Exception as exc:
                    if getattr(exc, "code", "") not in (
                        "TOO_CLOSE_TO_OUTRO",
                        "STALE",
                        "NOT_ENOUGH_CANDIDATES",
                    ):
                        raise
        return {}

    def _incumbent(self, room: RoomState) -> tuple[Any, Any] | None:
        assert room.now is not None
        current = self.gw._facts(room.now.track_id)
        entries = room.ordered_entries()
        if current is None or not entries:
            return None
        facts = self.gw._facts(entries[0].track_id)
        if facts is None:
            return None
        refusal = rules.eligibility(
            current,
            facts,
            tolerance_pct=self._tolerance(room),
            history=room.history,
            sentiment=Decimal(str(room.sentiment)),
        )
        return (entries[0], facts) if refusal is None else None

    def _open_locked(
        self, room: RoomState, opener: str, opener_id: str | None, requested: int
    ) -> dict[str, Any]:
        self._require_enabled(room)
        if room.battle is not None:
            raise self._error("BATTLE_ACTIVE", "A battle is already running")
        if room.now is None or room.status != "live" or room.now.phase != "playing":
            raise self._error("STALE", "A battle can only open while a track is playing")
        now = self.gw.clock.mono()
        current = self.gw._facts(room.now.track_id)
        if current is None:
            raise self._error("STALE", "Nothing is playing yet")

        still_ok: list[Challenger] = []
        for challenger in sorted(room.challengers.values(), key=lambda c: c.submitted_mono):
            facts = self.gw._facts(challenger.track_id)
            if facts is not None and (
                rules.eligibility(
                    current,
                    facts,
                    tolerance_pct=self._tolerance(room),
                    history=room.history,
                    sentiment=Decimal(str(room.sentiment)),
                )
                is None
            ):
                still_ok.append(challenger)
        incumbent = self._incumbent(room)
        track_ids = rules.choose_candidates(
            incumbent[0].track_id if incumbent else None, [c.track_id for c in still_ok]
        )
        if len(track_ids) < rules.MIN_CANDIDATES:
            raise self._error(
                "NOT_ENOUGH_CANDIDATES", "A battle needs at least two tracks that fit"
            )
        seconds = rules.plan_duration(
            requested, self._seconds_left(room, now), self.gw.settings.outro_window_seconds
        )
        if seconds is None:
            raise self._error("TOO_CLOSE_TO_OUTRO", "Not enough of this track is left for a battle")

        by_track = {c.track_id: c for c in still_ok}
        candidates = []
        for track_id in track_ids:
            if incumbent is not None and track_id == incumbent[0].track_id:
                added = incumbent[0].added_by
                name = room.participants[added].display_name if added in room.participants else ""
                candidates.append(Challenger(track_id, added, name, now))
            else:
                candidates.append(by_track[track_id])
        wall = self.gw._wall()
        battle = Battle(
            battle_id=self.gw.new_id(),
            opened_by=opener,
            opened_wall_ms=wall,
            closes_wall_ms=wall + seconds * 1000,
            closes_mono=now + seconds,
            candidates=candidates,
        )
        room.battle = battle
        self.gw._broadcast(room, Ev.CLASH_OPENED, self.opened_payload(room, battle, seconds))
        self.gw._log(
            room,
            "battleOpened",
            {
                "battleId": battle.battle_id,
                "openedBy": opener,
                "trackIds": track_ids,
                "seconds": seconds,
            },
            opener_id,
        )
        return {"battleId": battle.battle_id, "durationSeconds": seconds}

    def opened_payload(self, room: RoomState, battle: Battle, seconds: int) -> dict[str, Any]:
        return {
            "battleId": battle.battle_id,
            "openedBy": battle.opened_by,
            "durationSeconds": seconds,
            "closesAt": battle.closes_wall_ms,
            "candidates": [
                {"trackId": c.track_id, "submittedBy": c.user_id, "displayName": c.display_name}
                for c in battle.candidates
            ],
            "tallies": snapshots.tallies(battle),
        }

    async def open(
        self, room: RoomState, p: Participant, payload: ClashOpenPayload
    ) -> dict[str, Any]:
        async with hold_lock(room.lock, room.lounge_id):
            opener = "co_dj" if p.role == "co_dj" else "host"
            return self._open_locked(room, opener, p.user_id, payload.durationSeconds)

    async def vote(
        self, room: RoomState, p: Participant, payload: ClashVotePayload
    ) -> dict[str, Any]:
        self._require_enabled(room)
        wait = self.gw.vote_limiter.hit(p.user_id)
        if wait:
            raise self._error("RATE_LIMITED", f"Too many votes. Try again in {wait} seconds")
        async with hold_lock(room.lock, room.lounge_id):
            battle = room.battle
            if battle is None or battle.status != "open":
                raise self._error("BATTLE_CLOSED", "That battle has closed")
            if battle.battle_id != payload.battleId:
                raise self._error("STALE", "That is not the current battle")
            if payload.trackId not in {c.track_id for c in battle.candidates}:
                raise self._error("INVALID_PAYLOAD", "trackId: not a candidate in this battle")
            battle.votes[p.user_id] = payload.trackId
            self.gw._log(
                room,
                "battleVote",
                {"battleId": battle.battle_id, "trackId": payload.trackId},
                p.user_id,
            )
            now = self.gw.clock.mono()
            if now - battle.last_tally_mono >= TALLY_MIN_GAP_SECONDS:
                self._send_tally(room, battle, now)
            else:
                battle.tally_dirty = True
        return {"votedFor": payload.trackId}

    def _send_tally(self, room: RoomState, battle: Battle, now: float) -> None:
        battle.last_tally_mono, battle.tally_dirty = now, False
        counts = snapshots.tallies(battle)
        self.gw._broadcast(
            room,
            Ev.CLASH_TALLY,
            {"battleId": battle.battle_id, "tallies": counts, "totalVotes": sum(counts.values())},
        )

    def step(self, room: RoomState, now: float, effects: list[Effect]) -> None:
        battle = room.battle
        if battle is None:
            return
        if battle.status == "open":
            if now >= battle.closes_mono:
                self._close(room, battle, now, effects, force=False)
            elif battle.tally_dirty and now - battle.last_tally_mono >= TALLY_MIN_GAP_SECONDS:
                self._send_tally(room, battle, now)
        elif battle.decide_by_mono is not None and now >= battle.decide_by_mono:
            self._ai_break(room, battle, effects)

    def _close(
        self, room: RoomState, battle: Battle, now: float, effects: list[Effect], *, force: bool
    ) -> None:
        outcome = rules.decide([c.track_id for c in battle.candidates], battle.votes)
        if outcome.winner is not None:
            self._resolve(room, battle, outcome.winner, None, effects)
        elif force:
            battle.tied = outcome.tied
            self._ai_break(room, battle, effects)
        else:
            battle.status = "tie"
            battle.tied = outcome.tied
            battle.decide_by_mono = now + rules.TIE_DECIDE_SECONDS
            battle.decide_by_wall_ms = self.gw._wall() + rules.TIE_DECIDE_SECONDS * 1000
            self._send_tally(room, battle, now)
            self.gw._broadcast(
                room,
                Ev.CLASH_TIE,
                {
                    "battleId": battle.battle_id,
                    "tiedTrackIds": list(outcome.tied),
                    "decideBy": battle.decide_by_wall_ms,
                },
            )

    def _ai_break(self, room: RoomState, battle: Battle, effects: list[Effect]) -> None:
        current = self.gw._facts(room.now.track_id) if room.now else None
        tied = [f for t in battle.tied if (f := self.gw._facts(t)) is not None]
        if current is None or not tied:
            choice = battle.tied[0] if battle.tied else battle.candidates[0].track_id
        else:
            choice = rules.ai_tiebreak(
                current,
                tied,
                sentiment=Decimal(str(room.sentiment)),
                trend=Decimal(str(room.trend)),
                history=room.history,
                tolerance_pct=self._tolerance(room),
            )
        self._resolve(room, battle, choice, "ai", effects)

    async def force_resolve(
        self, room: RoomState, p: Participant, payload: BattlePayload
    ) -> dict[str, Any]:
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            battle = self._current(room, payload.battleId)
            if battle.status == "open":
                self._close(room, battle, self.gw.clock.mono(), effects, force=True)
            else:
                self._ai_break(room, battle, effects)
        for effect in effects:
            await effect()
        return {}

    async def tiebreak(
        self, room: RoomState, p: Participant, payload: TiebreakPayload
    ) -> dict[str, Any]:
        effects: list[Effect] = []
        async with hold_lock(room.lock, room.lounge_id):
            battle = self._current(room, payload.battleId)
            if battle.status != "tie":
                raise self._error("BATTLE_CLOSED", "There is no tie to break")
            if payload.trackId not in battle.tied:
                raise self._error("INVALID_PAYLOAD", "trackId: not one of the tied tracks")
            self._resolve(room, battle, payload.trackId, "host", effects)
        for effect in effects:
            await effect()
        return {}

    def _current(self, room: RoomState, battle_id: str) -> Battle:
        battle = room.battle
        if battle is None:
            raise self._error("BATTLE_CLOSED", "That battle has closed")
        if battle.battle_id != battle_id:
            raise self._error("STALE", "That is not the current battle")
        return battle

    def _resolve(
        self,
        room: RoomState,
        battle: Battle,
        winner_track: str,
        broken_by: str | None,
        effects: list[Effect],
    ) -> None:
        entry = next((e for e in room.entries if e.track_id == winner_track), None)
        if entry is None:
            maker = next((c for c in battle.candidates if c.track_id == winner_track), None)
            entry_id = self.gw.new_id()
            room.entries = qsm.add(
                room.entries,
                entry_id=entry_id,
                track_id=winner_track,
                added_by=maker.user_id if maker else None,
                source="battle",
            )
            entry = qsm.find(room.entries, entry_id)
        room.battle_winner = entry.entry_id
        room.touch(entry)
        counts = snapshots.tallies(battle)
        total = sum(counts.values())
        room.battle, room.challengers = None, {}
        room.battles_held += 1
        self.gw._commit(
            room,
            "battle",
            None,
            [
                (
                    "battleResolved",
                    {
                        "battleId": battle.battle_id,
                        "winnerTrackId": winner_track,
                        "tallies": counts,
                        "tieBrokenBy": broken_by,
                    },
                )
            ],
        )
        self.gw._broadcast(
            room,
            Ev.CLASH_RESOLVED,
            {
                "battleId": battle.battle_id,
                "winnerTrackId": winner_track,
                "entryId": entry.entry_id,
                "tallies": counts,
                "totalVotes": total,
                "tieBrokenBy": broken_by,
            },
        )
        self._announce(room, battle, winner_track, counts, total, broken_by)
        opener = battle.opened_by if battle.opened_by in ("host", "co_dj", "ai") else "host"
        self.gw.writer.append_battle(
            BattleRecord(
                uuid.UUID(battle.battle_id),
                room.lounge_id,
                opener,
                battle.opened_wall_ms,
                battle.closes_wall_ms,
                winner_track,
                broken_by,
                tuple(
                    (c.track_id, c.user_id, counts.get(c.track_id, 0)) for c in battle.candidates
                ),
                tuple((u, t) for u, t in battle.votes.items()),
            )
        )
        self.gw._after_queue_change(room, effects, redecide=True)

    def _announce(
        self,
        room: RoomState,
        battle: Battle,
        winner_track: str,
        counts: dict[str, int],
        total: int,
        broken_by: str | None,
    ) -> None:
        winner = self.gw._facts(winner_track)
        if winner is None:
            return
        others = [
            f
            for c in battle.candidates
            if c.track_id != winner_track and (f := self.gw._facts(c.track_id)) is not None
        ]
        text = rules.banter(
            winner,
            others,
            winner_votes=counts.get(winner_track, 0),
            total_votes=total,
            broken_by=broken_by,
        )
        payload = {
            "text": text,
            "relatedTrackId": winner_track,
            "sourceEvents": [],
            "generator": "template",
            "kind": "battle",
            "ts": self.gw._wall(),
        }
        room.feed.append(payload)
        self.gw._broadcast(room, Ev.DJ_ANNOUNCEMENT, payload)

    def reset_for_track(self, room: RoomState) -> None:
        had = bool(room.challengers) or room.battle is not None
        room.challengers, room.battle = {}, None
        if had:
            self.gw._broadcast(room, Ev.CLASH_PENDING, {"challengers": []})
