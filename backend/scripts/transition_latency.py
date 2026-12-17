from __future__ import annotations

import asyncio
import statistics
import sys

import httpx

from scripts.live_room_check import API, Tab, register

TARGET_P95_MS = 3000


async def one(http: httpx.AsyncClient, token: str, seed: dict, index: int) -> dict:
    h = {"Authorization": f"Bearer {token}"}
    created = await http.post(
        "/lounges",
        json={"seedTrackId": seed["trackId"], "vibeProfile": f"Latency {index}"},
        headers=h,
    )
    created.raise_for_status()
    lounge_id = created.json()["loungeId"]
    tab = Tab(f"l{index}", token, lounge_id)
    await tab.open()
    (await http.post(f"/lounges/{lounge_id}/start", headers=h)).raise_for_status()
    try:
        outro = await find(tab, is_outro, seed["durationSeconds"] + 30)
        line = await find(tab, lambda m: m["event"] == "lounge.ai.dj_announcement", 20)
    except TimeoutError as seen:
        print(f"lounge {index}: no outro or no announcement; events seen: {seen}")
        raise
    finally:
        await tab.ws.close()  # type: ignore[union-attr]
        await http.post(f"/lounges/{lounge_id}/end", headers=h)
    return {
        "track": seed["trackId"],
        "ms": (line["_at"] - outro["_at"]) * 1000,
        "generator": line["payload"]["generator"],
        "words": len(line["payload"]["text"].split()),
    }


def is_outro(m: dict) -> bool:
    return m["event"] == "lounge.nowplaying.update" and m["payload"].get("phase") == "outro"


async def find(tab: Tab, match, within: float, after: int = 0) -> dict:
    deadline = asyncio.get_running_loop().time() + within
    while asyncio.get_running_loop().time() < deadline:
        for m in tab.events[after:]:
            if match(m):
                return m
        await asyncio.sleep(0.01)
    raise TimeoutError(sorted({m["event"] for m in tab.events}))


async def main(count: int) -> int:
    async with httpx.AsyncClient(base_url=API, timeout=20) as http:
        _, token = await register(http, "Host")
        h = {"Authorization": f"Bearer {token}"}
        tracks = (await http.get("/tracks?limit=100", headers=h)).json()["items"]
        shortest = sorted(tracks, key=lambda t: t["durationSeconds"])[:count]
        print(f"{count} lounges on tracks of {[t['durationSeconds'] for t in shortest]} seconds")
        results = await asyncio.gather(*(one(http, token, t, i) for i, t in enumerate(shortest)))
    print(f"\n{'track':8} {'ms':>8}  generator  words")
    for r in results:
        print(f"{r['track']:8} {r['ms']:8.1f}  {r['generator']:9}  {r['words']}")
    times = [r["ms"] for r in results]
    claude = sum(1 for r in results if r["generator"] == "claude")
    p95 = sorted(times)[min(len(times) - 1, int(0.95 * len(times)))]
    print(
        f"\nsamples={len(times)} median={statistics.median(times):.1f} p95={p95:.1f} "
        f"max={max(times):.1f} ms; written by Claude: {claude}/{len(times)}"
    )
    ok = p95 < TARGET_P95_MS
    print(
        f"KPI-2 target P95 under {TARGET_P95_MS} ms: {'met' if ok else 'NOT met'}"
        f"{'' if claude else ' (template path only: no sample used Claude)'}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 6)))
