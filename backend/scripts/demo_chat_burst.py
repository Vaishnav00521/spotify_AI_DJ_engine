from __future__ import annotations

import asyncio
import sys
import time

import httpx

from scripts.live_room_check import API, Tab, register

WARM = [
    "this track is amazing, I love it",
    "what a banger, so good",
    "best set ever, the vibe is perfect",
    "love this groove, great pick",
    "wow this is fire",
    "the drop was incredible",
    "this is so good, keep it coming",
    "perfect mix, I love this room",
]
COMPLAINTS = [
    "this is boring, I hate it",
    "so bad, turn it off",
    "terrible track, awful mix",
    "ugh this is the worst",
    "I'm so bored of this",
    "this sucks, really annoying",
    "horrible, skip it please",
    "awful, I hate this song",
    "this is trash",
    "boring and bad, skip",
]
NAMES = ("Host", "Ava", "Ben")


def bar(score: float) -> str:
    filled = round(score * 30)
    return "#" * filled + "." * (30 - filled)


async def main(existing_code: str | None) -> int:
    async with httpx.AsyncClient(base_url=API, timeout=10) as http:
        if existing_code:
            _, token = await register(http, "Ava")
            joined = await http.post(
                "/lounges/join",
                json={"inviteCode": existing_code},
                headers={"Authorization": f"Bearer {token}"},
            )
            if joined.status_code != 200:
                print(f"could not join {existing_code}: {joined.status_code} {joined.text[:120]}")
                return 2
            lounge_id = joined.json()["loungeId"]
            tabs = [Tab("ava", token, lounge_id)]
            await tabs[0].open()
            await asyncio.sleep(0.5)
            h: dict[str, str] = {}
        else:
            tokens = [(await register(http, n))[1] for n in NAMES]
            h = {"Authorization": f"Bearer {tokens[0]}"}
            created = await http.post(
                "/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "Burst demo"}, headers=h
            )
            created.raise_for_status()
            lounge_id, code = created.json()["loungeId"], created.json()["inviteCode"]
            for t in tokens[1:]:
                join = await http.post(
                    "/lounges/join",
                    json={"inviteCode": code},
                    headers={"Authorization": f"Bearer {t}"},
                )
                join.raise_for_status()
            tabs = [Tab(n.lower(), t, lounge_id) for n, t in zip(NAMES, tokens, strict=True)]
            for tab in tabs:
                await tab.open()
            await asyncio.sleep(0.5)
            (await http.post(f"/lounges/{lounge_id}/start", headers=h)).raise_for_status()

        t0 = time.perf_counter()
        marks: dict[str, float] = {}

        async def speak(lines: list[str], phase: str, gap: float) -> None:
            marks[phase] = time.perf_counter() - t0
            for i, line in enumerate(lines):
                await tabs[i % len(tabs)].call("lounge.chat.send", {"body": line})
                await asyncio.sleep(gap)

        await speak(WARM + WARM, "warm", 3.0)
        await asyncio.sleep(2.0)
        await speak(COMPLAINTS, "burst", 1.5)
        await asyncio.sleep(4)

        seen = [
            (m["_at"] - t0, m["payload"])
            for m in tabs[0].events
            if m["event"] == "lounge.sentiment.score" and m["_at"] >= t0
        ]
        burst_at = marks["burst"]
        print("  time  score  trend   (every ~4 s)")
        last_print = -10.0
        for at, p in seen:
            if at - last_print < 3.9:
                continue
            last_print = at
            phase = "complaints" if at >= burst_at else "warm"
            print(
                f"{at:6.1f}s  {p['rollingScore']:.2f} {p['trend']:+.2f}  {bar(p['rollingScore'])}"
                f" n={p['sampleSize']:<2} {phase}"
            )
        peak = max((p["rollingScore"] for at, p in seen if at < burst_at), default=0.5)
        after = [(at, p["rollingScore"]) for at, p in seen if at >= burst_at]
        below_neutral = next((at - burst_at for at, s in after if s < 0.5), None)
        below_low = next((at - burst_at for at, s in after if s < 0.4), None)
        print(f"\nhighest score before the complaints: {peak:.2f}")
        for label, value in (
            ("below 0.5 (neutral)", below_neutral),
            ("below 0.4 (Mellow)", below_low),
        ):
            when = f"{value:.1f} s after the first complaint" if value is not None else "never"
            print(f"first broadcast {label}: {when}")
        shifted = below_neutral is not None and below_neutral <= 60
        print(f"AC-2.3 (visible change within one 60 s window): {'met' if shifted else 'NOT met'}")
        if not existing_code:
            (await http.post(f"/lounges/{lounge_id}/end", headers=h)).raise_for_status()
        await asyncio.sleep(0.3)
    return 0 if shifted else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    code_arg = args[args.index("--code") + 1] if "--code" in args else None
    sys.exit(asyncio.run(main(code_arg)))
