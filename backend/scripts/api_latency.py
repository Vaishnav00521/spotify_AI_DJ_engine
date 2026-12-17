from __future__ import annotations

import asyncio
import os
import platform
import statistics
import sys
import time

import httpx

from scripts.live_room_check import API

REQUESTS = 500
AI_REQUESTS = 20
TARGET_P95_MS = 200


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


async def main() -> int:
    print(
        f"machine: {platform.platform()} · python {platform.python_version()} · "
        f"{REQUESTS} requests each ({AI_REQUESTS} for the AI endpoint)"
    )
    async with httpx.AsyncClient(base_url=API, timeout=20) as http:
        login = await http.post(
            "/auth/login",
            data={"username": "host@example.com", "password": os.environ["SEED_HOST_PASSWORD"]},
        )
        login.raise_for_status()
        h = {"Authorization": f"Bearer {login.json()['accessToken']}"}
        created = await http.post(
            "/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "Latency check"}, headers=h
        )
        created.raise_for_status()
        lounge = created.json()["loungeId"]
        (await http.post(f"/lounges/{lounge}/start", headers=h)).raise_for_status()
        tracks = (await http.get("/tracks?limit=100", headers=h)).json()["items"]
        candidates = [t["trackId"] for t in tracks if t["trackId"] != "t_2001"][:10]
        segue = {
            "currentTrackId": "t_2001",
            "currentTs": 200,
            "candidateTrackIds": candidates,
            "currentSentimentScore": 0.5,
        }
        plan: list[tuple[str, str, str, dict | None, bool]] = [
            ("GET /health", "GET", "/health", None, False),
            ("GET /users/me", "GET", "/users/me", None, False),
            ("GET /users/me/dashboard", "GET", "/users/me/dashboard", None, False),
            ("GET /tracks?limit=50", "GET", "/tracks?limit=50", None, False),
            ("GET /tracks/{id}", "GET", "/tracks/t_2001", None, False),
            (
                "GET /tracks/{id}/acoustic-profile",
                "GET",
                "/tracks/t_2001/acoustic-profile",
                None,
                False,
            ),
            ("GET /lounges/{id}", "GET", f"/lounges/{lounge}", None, False),
            ("GET /lounges/{id}/queue", "GET", f"/lounges/{lounge}/queue", None, False),
            ("GET /lounges/{id}/chat", "GET", f"/lounges/{lounge}/chat?limit=50", None, False),
            ("GET /analytics/lounges/{id}", "GET", f"/analytics/lounges/{lounge}", None, False),
            ("GET /recommendations/me", "GET", "/recommendations/me?limit=10", None, False),
            ("POST /lounges/{id}/ai/segue", "POST", f"/lounges/{lounge}/ai/segue", segue, True),
        ]
        rows: list[tuple[str, list[float], int, bool]] = []
        for label, method, path, body, is_ai in plan:
            times: list[float] = []
            failures = 0
            for _ in range(AI_REQUESTS if is_ai else REQUESTS):
                started = time.perf_counter()
                r = await http.request(method, path, headers=h, **({"json": body} if body else {}))
                times.append((time.perf_counter() - started) * 1000)
                failures += 0 if r.status_code < 400 else 1
            rows.append((label, times, failures, is_ai))
        (await http.post(f"/lounges/{lounge}/end", headers=h)).raise_for_status()

    print(f"\n{'endpoint':36} {'p50':>7} {'p95':>7} {'p99':>7} {'max':>8}  errors")
    ok = True
    for label, times, failures, is_ai in rows:
        flag = "" if is_ai or pct(times, 0.95) < TARGET_P95_MS else "  <-- over target"
        ok = ok and (is_ai or pct(times, 0.95) < TARGET_P95_MS) and failures == 0
        print(
            f"{label:36} {statistics.median(times):7.1f} {pct(times, 0.95):7.1f} "
            f"{pct(times, 0.99):7.1f} {max(times):8.1f}  {failures}{flag}"
        )
    print(
        f"\nnon-AI P95 target: under {TARGET_P95_MS} ms (NFR-P1); "
        f"all within target and error-free: {ok}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
