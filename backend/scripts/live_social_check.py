from __future__ import annotations

import asyncio
import statistics
import sys
import time

import httpx

from scripts.live_room_check import API, Tab, check, register


def events(tab: Tab, name: str) -> list[dict]:
    return [m for m in tab.events if m["event"] == name]


def fits(playing: dict, other: dict, tolerance_pct: float = 8.0) -> bool:
    a, b = playing["acoustic"], other["acoustic"]
    if abs(b["bpm"] - a["bpm"]) / a["bpm"] * 100 > tolerance_pct:
        return False
    na, nb = int(a["camelotKey"][:-1]), int(b["camelotKey"][:-1])
    same_letter = a["camelotKey"][-1] == b["camelotKey"][-1]
    return (na == nb) or (same_letter and (na - nb) % 12 in (1, 11))


async def main() -> int:
    results: list[bool] = []
    async with httpx.AsyncClient(base_url=API, timeout=10) as http:
        _, host_tok = await register(http, "Host")
        ava_id, a_tok = await register(http, "Ava")
        ben_id, b_tok = await register(http, "Ben")
        h = {"Authorization": f"Bearer {host_tok}"}
        created = await http.post(
            "/lounges",
            json={"seedTrackId": "t_2001", "vibeProfile": "Phase 3 live check"},
            headers=h,
        )
        created.raise_for_status()
        lounge_id, code = created.json()["loungeId"], created.json()["inviteCode"]
        for tok in (a_tok, b_tok):
            join = await http.post(
                "/lounges/join",
                json={"inviteCode": code},
                headers={"Authorization": f"Bearer {tok}"},
            )
            join.raise_for_status()
        host, ava, ben = (
            Tab("host", host_tok, lounge_id),
            Tab("ava", a_tok, lounge_id),
            Tab("ben", b_tok, lounge_id),
        )
        for t in (host, ava, ben):
            await t.open()
            await asyncio.sleep(0.15)
        await asyncio.sleep(0.4)
        start = asyncio.create_task(host.wait("lounge.queue.update"))
        (await http.post(f"/lounges/{lounge_id}/start", headers=h)).raise_for_status()
        await start
        tabs = (host, ava, ben)
        promoted = await host.call("lounge.mod.set_co_dj", {"userId": ava_id, "isCoDj": True})
        results.append(check("the host can make Ava a Co-DJ", promoted["event"] == "lounge.ack"))

        waiters = [asyncio.create_task(t.wait("lounge.chat.message")) for t in tabs]
        sent_at = time.perf_counter()
        reply = await ava.call(
            "lounge.chat.send", {"body": "this drop is amazing, I love this track"}
        )
        got = await asyncio.gather(*waiters)
        latency_ms = [(m["_at"] - sent_at) * 1000 for m in got]
        results.append(check("chat send is acknowledged", reply["event"] == "lounge.ack"))
        results.append(
            check(
                "every tab receives the message, labelled positive",
                all(m["payload"]["sentimentBucket"] == "positive" for m in got),
                str([m["payload"]["sentimentBucket"] for m in got]),
            )
        )
        print(f"INFO  send -> delivered to each tab: {[round(x, 1) for x in latency_ms]} ms")
        results.append(
            check(
                "chat reaches everyone in under 500 ms",
                max(latency_ms) < 500,
                f"max {max(latency_ms):.1f} ms",
            )
        )

        deadline = time.perf_counter() + 6
        score = None
        while time.perf_counter() < deadline and score is None:
            for m in reversed(events(ben, "lounge.sentiment.score")):
                if m["payload"]["sampleSize"] >= 1:
                    score = m["payload"]
                    break
            await asyncio.sleep(0.2)
        results.append(
            check(
                "a sentiment score above neutral is broadcast after positive chat",
                score is not None and score["rollingScore"] > 0.5,
                str(score),
            )
        )

        mid = got[0]["payload"]["messageId"]
        waiters = [asyncio.create_task(t.wait("lounge.chat.reaction")) for t in tabs]
        await ben.call("lounge.chat.react", {"messageId": mid, "emoji": "🔥"})
        reacted = await asyncio.gather(*waiters)
        results.append(
            check(
                "a reaction is counted and broadcast",
                all(m["payload"]["count"] == 1 and m["payload"]["emoji"] == "🔥" for m in reacted),
            )
        )
        bad = await ben.call("lounge.chat.react", {"messageId": mid, "emoji": "💩"})
        results.append(
            check(
                "an emoji outside the allow-list is refused",
                bad["event"] == "lounge.error",
                bad["payload"].get("code", ""),
            )
        )

        denied = await ben.call("lounge.mod.lock", {"locked": True})
        results.append(
            check(
                "a listener cannot lock the lounge",
                denied["event"] == "lounge.error" and denied["payload"]["code"] == "FORBIDDEN",
                denied["payload"].get("code", ""),
            )
        )
        await host.call("lounge.mod.mute", {"userId": ben_id, "muted": True})
        muted = await ben.call("lounge.chat.send", {"body": "can anyone hear me"})
        results.append(
            check(
                "a muted listener's chat is refused",
                muted["event"] == "lounge.error" and muted["payload"]["code"] == "MUTED",
                muted["payload"].get("code", ""),
            )
        )
        await host.call("lounge.mod.mute", {"userId": ben_id, "muted": False})
        again = await ben.call("lounge.chat.send", {"body": "thanks, I'm back"})
        results.append(check("unmuted, they can chat again", again["event"] == "lounge.ack"))

        waiters = [asyncio.create_task(t.wait("lounge.ai.answer")) for t in tabs]
        asked = await ben.call("lounge.ai.ask", {"question": "What is a riser?"})
        answers = await asyncio.gather(*waiters)
        a = answers[0]["payload"]
        results.append(check("the question is acknowledged", asked["event"] == "lounge.ack"))
        results.append(
            check(
                "everyone sees the answer, with at least one source note",
                all(m["payload"]["questionId"] == a["questionId"] for m in answers)
                and len(a["sourceEvents"]) >= 1
                and a["confidence"] in ("grounded", "partial"),
                f"confidence={a['confidence']} sources={a['sourceEvents']} generator={a['generator']}",
            )
        )
        waiters = [asyncio.create_task(t.wait("lounge.ai.answer")) for t in tabs]
        await ava.call("lounge.ai.ask", {"question": "Who won the football match last night?"})
        football = (await asyncio.gather(*waiters))[0]["payload"]
        print(
            f"INFO  'Who won the football match last night?' -> confidence={football['confidence']} "
            f"sources={football['sourceEvents']}"
        )
        waiters = [asyncio.create_task(t.wait("lounge.ai.answer")) for t in tabs]
        await host.call("lounge.ai.ask", {"question": "What is the capital of Peru?"})
        nothing = (await asyncio.gather(*waiters))[0]["payload"]
        results.append(
            check(
                "a question with no word in common with any note gets a no-data answer, no sources",
                nothing["confidence"] == "no_data" and nothing["sourceEvents"] == [],
                f"confidence={nothing['confidence']}",
            )
        )

        page = (await http.get("/tracks?limit=100", headers=h)).json()["items"]
        playing = next(t for t in page if t["trackId"] == "t_2001")
        in_queue = {
            q["trackId"]
            for q in next(
                m["payload"]["queue"]
                for m in reversed(host.events)
                if m["event"] in ("lounge.queue.update", "lounge.state.snapshot")
            )
        }
        accepted: list[str] = []
        refused: list[str] = []
        pair = [ava, ben]
        opened = asyncio.create_task(ava.wait("lounge.soundclash.open", within=10))
        for track in page:
            if (
                track["trackId"] == "t_2001"
                or track["trackId"] in in_queue
                or not fits(playing, track)
                or len(accepted) == 2
            ):
                continue
            who = pair[len(accepted)]
            r = await who.call("lounge.soundclash.submit", {"trackId": track["trackId"]})
            if r["event"] == "lounge.ack":
                accepted.append(track["trackId"])
            else:
                refused.append(r["payload"]["code"])
        results.append(
            check(
                "two compatible challengers were accepted",
                len(accepted) == 2,
                f"accepted={accepted}; refusals seen={sorted(set(refused))}",
            )
        )
        battle = (await opened)["payload"]
        results.append(
            check(
                "the AI DJ opened the vote once two challengers were in",
                battle["openedBy"] == "ai" and len(battle["candidates"]) == 2,
                f"battle={battle['battleId']}",
            )
        )
        winner, other = accepted
        await ava.call(
            "lounge.soundclash.vote", {"battleId": battle["battleId"], "trackId": winner}
        )
        await ben.call(
            "lounge.soundclash.vote", {"battleId": battle["battleId"], "trackId": winner}
        )
        await host.call(
            "lounge.soundclash.vote", {"battleId": battle["battleId"], "trackId": other}
        )
        await asyncio.sleep(0.6)
        tally = events(host, "lounge.soundclash.tally")[-1]["payload"]["tallies"]
        results.append(
            check(
                "the broadcast tally matches the votes cast",
                tally == {winner: 2, other: 1},
                str(tally),
            )
        )
        waiters = [asyncio.create_task(t.wait("lounge.soundclash.resolved")) for t in tabs]
        await ava.call("lounge.soundclash.force_resolve", {"battleId": battle["battleId"]})
        resolved = await asyncio.gather(*waiters)
        r0 = resolved[0]["payload"]
        results.append(
            check(
                "closing the vote names the majority track the winner in every tab",
                all(m["payload"]["winnerTrackId"] == winner for m in resolved),
                f"winner={r0['winnerTrackId']} tallies={r0['tallies']}",
            )
        )
        queue = next(
            m["payload"]["queue"]
            for m in reversed(host.events)
            if m["event"] in ("lounge.queue.update", "lounge.state.snapshot")
        )
        results.append(
            check(
                "the winner is first in the queue",
                bool(queue) and queue[0]["trackId"] == winner,
                f"first={queue[0]['trackId'] if queue else None}",
            )
        )

        hist = await http.get(f"/lounges/{lounge_id}/chat?limit=50", headers=h)
        items = hist.json()["items"]
        results.append(
            check(
                "chat history is served newest first",
                hist.status_code == 200
                and len(items) >= 3
                and items[0]["sentAt"] >= items[-1]["sentAt"],
                f"{len(items)} items",
            )
        )

        await asyncio.sleep(2.2)
        (await http.post(f"/lounges/{lounge_id}/end", headers=h)).raise_for_status()
        await asyncio.sleep(0.8)
        summary = (await http.get(f"/analytics/lounges/{lounge_id}", headers=h)).json()
        print(f"INFO  summary: {summary}")
        results.append(
            check(
                "the session summary counts the questions, the battle and the people",
                summary["aiQuestions"] == 3
                and summary["battlesHeld"] == 1
                and summary["peakConcurrent"] == 3,
                f"questions={summary['aiQuestions']} battles={summary['battlesHeld']} "
                f"peak={summary['peakConcurrent']}",
            )
        )
        results.append(
            check(
                "an average mood is recorded",
                summary["avgSentiment"] is not None and len(summary["sentimentTimeline"]) >= 1,
                f"avg={summary['avgSentiment']} points={len(summary['sentimentTimeline'])}",
            )
        )
        as_listener = await http.get(
            f"/analytics/lounges/{lounge_id}", headers={"Authorization": f"Bearer {b_tok}"}
        )
        results.append(
            check(
                "a participant can read the same summary (API.md: participant, host or admin)",
                as_listener.status_code == 200 and as_listener.json() == summary,
                str(as_listener.status_code),
            )
        )
        signed_out = await http.get(f"/analytics/lounges/{lounge_id}")
        results.append(
            check(
                "someone not signed in is refused",
                signed_out.status_code == 401,
                str(signed_out.status_code),
            )
        )
        await asyncio.sleep(0.5)
        results.append(
            check(
                "every socket was closed with 4410 when the lounge ended",
                all(t.closed == 4410 for t in tabs),
                str([t.closed for t in tabs]),
            )
        )
        if latency_ms:
            print(f"INFO  median chat delivery {statistics.median(latency_ms):.1f} ms")
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
