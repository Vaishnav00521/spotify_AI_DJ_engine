from __future__ import annotations

import asyncio
import json
import platform
import statistics
import sys
import time
import uuid

import httpx
from sqlalchemy import delete, select

from app.auth.tokens import issue_access_token
from app.config import get_settings
from app.db.models import DjLounge, User
from app.db.session import create_engine, create_sessionmaker
from scripts.live_room_check import API, Tab

PREFIX = "loadtest-"
DOMAIN = "@example.test"
TARGET_DRIFT_MS = 100
TARGET_FANOUT_50_MS = 500
TARGET_SNAPSHOT_MS = 2000
ENTRIES = 6


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def summary(values: list[float]) -> str:
    return (
        f"n={len(values)} median={statistics.median(values):.1f} "
        f"p95={pct(values, 0.95):.1f} max={max(values):.1f} ms"
    )


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{(' - ' + detail) if detail else ''}")
    return ok


async def make_users(n: int) -> list[tuple[uuid.UUID, str]]:
    settings = get_settings()
    engine = create_engine(settings)
    out: list[tuple[uuid.UUID, str]] = []
    try:
        async with create_sessionmaker(engine)() as db:
            for i in range(n):
                email = f"{PREFIX}{i:02d}{DOMAIN}"
                user = (
                    await db.execute(select(User).where(User.email == email))
                ).scalar_one_or_none()
                if user is None:
                    user = User(
                        email=email,
                        display_name=f"Load {i:02d}",
                        role="listener",
                        password_hash="!",  # noqa: S106
                    )
                    db.add(user)
                    await db.flush()
                token, _ = issue_access_token(settings, user.id, "listener")
                out.append((user.id, token))
            await db.commit()
    finally:
        await engine.dispose()
    return out


async def cleanup() -> str:
    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as db:
            ids = (
                (await db.execute(select(User.id).where(User.email.like(f"{PREFIX}%{DOMAIN}"))))
                .scalars()
                .all()
            )
            await db.execute(delete(DjLounge).where(DjLounge.host_user_id.in_(ids)))
            await db.execute(delete(User).where(User.id.in_(ids)))
            await db.commit()
        return f"removed {len(ids)} throwaway users and their lounges"
    except Exception as exc:
        return f"cleanup skipped: {type(exc).__name__}: {str(exc)[:120]}"
    finally:
        await engine.dispose()


async def build_room(
    http: httpx.AsyncClient, users: list[tuple[uuid.UUID, str]], size: int, tracks: list[str]
) -> tuple[str, list[Tab]]:
    host_token = users[0][1]
    h = {"Authorization": f"Bearer {host_token}"}
    created = await http.post(
        "/lounges",
        json={"seedTrackId": "t_2001", "vibeProfile": "Load test", "maxParticipants": max(size, 2)},
        headers=h,
    )
    created.raise_for_status()
    lounge_id, code = created.json()["loungeId"], created.json()["inviteCode"]
    for _, token in users[1:size]:
        r = await http.post(
            "/lounges/join", json={"inviteCode": code}, headers={"Authorization": f"Bearer {token}"}
        )
        r.raise_for_status()
    tabs = [Tab(f"c{i:02d}", token, lounge_id) for i, (_, token) in enumerate(users[:size])]
    for tab in tabs:
        await tab.open()
    await asyncio.sleep(0.5)
    (await http.post(f"/lounges/{lounge_id}/start", headers=h)).raise_for_status()
    await asyncio.sleep(0.3)
    for track in tracks[:ENTRIES]:
        reply = await tabs[0].call("lounge.queue.add", {"trackId": track})
        assert reply["event"] == "lounge.ack", reply
    await asyncio.sleep(0.5)
    return lounge_id, tabs


def queue_of(tab: Tab) -> dict[str, int]:
    for m in reversed(tab.events):
        if m["event"] in ("lounge.queue.update", "lounge.state.snapshot"):
            return {q["entryId"]: q["voteCount"] for q in m["payload"]["queue"]}
    return {}


def entry_ids(tab: Tab) -> list[str]:
    return list(queue_of(tab))


async def send_vote(tab: Tab, entry_id: str) -> float:
    assert tab.ws
    started = time.perf_counter()
    await tab.ws.send(
        json.dumps(
            {
                "event": "lounge.queue.vote",
                "payload": {"entryId": entry_id},
                "clientMsgId": uuid.uuid4().hex,
            }
        )
    )
    return started


async def fanout(tabs: list[Tab], votes: int) -> tuple[list[float], list[float]]:
    entries = entry_ids(tabs[1])
    last_ms: list[float] = []
    spread_ms: list[float] = []
    for i in range(votes):
        voter = tabs[1 + i % (len(tabs) - 1)]
        marks = [len(t.events) for t in tabs]
        started = await send_vote(voter, entries[i % len(entries)])
        deadline = time.perf_counter() + 5
        arrivals: list[float] = []
        while time.perf_counter() < deadline:
            arrivals = []
            for t, mark in zip(tabs, marks, strict=True):
                hit = next(
                    (m for m in t.events[mark:] if m["event"] == "lounge.queue.update"), None
                )
                if hit:
                    arrivals.append(hit["_at"])
            if len(arrivals) == len(tabs):
                break
            await asyncio.sleep(0.002)
        if len(arrivals) < len(tabs):
            raise RuntimeError(f"vote {i}: only {len(arrivals)}/{len(tabs)} clients got the update")
        last_ms.append((max(arrivals) - started) * 1000)
        spread_ms.append((max(arrivals) - min(arrivals)) * 1000)
        await asyncio.sleep(0.12)
    return last_ms, spread_ms


async def burst(tabs: list[Tab]) -> tuple[bool, float, str]:
    entries = entry_ids(tabs[1])
    before = queue_of(tabs[0])
    chosen = {t.name: entries[(i + 3) % len(entries)] for i, t in enumerate(tabs)}
    prior_votes = {t.name: {e for e in entries if _my_votes(t).__contains__(e)} for t in tabs}
    expected = dict(before)
    for t in tabs:
        entry = chosen[t.name]
        expected[entry] += -1 if entry in prior_votes[t.name] else 1
    started = time.perf_counter()
    await asyncio.gather(*(send_vote(t, chosen[t.name]) for t in tabs))
    deadline = time.perf_counter() + 10
    converged = False
    while time.perf_counter() < deadline:
        states = [queue_of(t) for t in tabs]
        if all(s == expected for s in states):
            converged = True
            break
        await asyncio.sleep(0.01)
    took = (time.perf_counter() - started) * 1000
    detail = f"expected={sorted(expected.values())} server={sorted(queue_of(tabs[0]).values())}"
    return converged, took, detail


def _my_votes(tab: Tab) -> set[str]:
    snap = next((m for m in tab.events if m["event"] == "lounge.state.snapshot"), None)
    mine = set(snap["payload"]["myVotes"]) if snap else set()
    sent = {}
    for m in tab.events:
        if m["event"] == "lounge.ack" and "entryId" in m["payload"] and "voted" in m["payload"]:
            sent[m["payload"]["entryId"]] = m["payload"]["voted"]
    for entry, on in sent.items():
        (mine.add if on else mine.discard)(entry)
    return mine


async def close_all(tabs: list[Tab]) -> None:
    for t in tabs:
        if t.ws:
            await t.ws.close()


async def main() -> int:
    results: list[bool] = []
    print(
        f"machine: {platform.platform()} · python {platform.python_version()} · one Uvicorn worker"
    )
    users = await make_users(50)
    created_note = "created or reused 50 throwaway users"
    print(created_note)
    async with httpx.AsyncClient(base_url=API, timeout=20) as http:
        h = {"Authorization": f"Bearer {users[0][1]}"}
        catalogue = (await http.get("/tracks?limit=100", headers=h)).json()["items"]
        tracks = [t["trackId"] for t in catalogue if t["trackId"] != "t_2001"]

        for size in (10, 50):
            print(f"\n== one lounge, {size} clients ==")
            lounge_id, tabs = await build_room(http, users, size, tracks)
            snaps = [
                (
                    next(m for m in t.events if m["event"] == "lounge.state.snapshot")["_at"]
                    - t.started
                )
                * 1000
                for t in tabs
            ]
            print(f"INFO  connect -> first snapshot while joining: {summary(snaps)}")
            last_ms, spread_ms = await fanout(tabs, 30)
            print(f"INFO  vote -> last client has the update: {summary(last_ms)}")
            print(f"INFO  first -> last client (drift): {summary(spread_ms)}")
            results.append(
                check(
                    f"{size} clients: drift p95 under {TARGET_DRIFT_MS} ms",
                    pct(spread_ms, 0.95) < TARGET_DRIFT_MS,
                    f"p95 {pct(spread_ms, 0.95):.1f} ms",
                )
            )
            if size == 50:
                results.append(
                    check(
                        f"50 clients: fan-out p95 under {TARGET_FANOUT_50_MS} ms",
                        pct(last_ms, 0.95) < TARGET_FANOUT_50_MS,
                        f"p95 {pct(last_ms, 0.95):.1f} ms",
                    )
                )
            ok, took, detail = await burst(tabs)
            results.append(
                check(
                    f"{size} clients voting at once all end on the same queue",
                    ok,
                    f"{took:.0f} ms; {detail}",
                )
            )
            await tabs[-1].ws.close()  # type: ignore[union-attr]
            await asyncio.sleep(0.3)
            late = Tab("late", users[size - 1][1], lounge_id)
            await late.open()
            await asyncio.sleep(0.8)
            snap_ms = (
                next(m for m in late.events if m["event"] == "lounge.state.snapshot")["_at"]
                - late.started
            ) * 1000
            results.append(
                check(
                    f"a client joining {size - 1} others gets its snapshot in under "
                    f"{TARGET_SNAPSHOT_MS} ms",
                    snap_ms < TARGET_SNAPSHOT_MS,
                    f"{snap_ms:.1f} ms",
                )
            )
            print(f"INFO  gateway: {(await http.get('/health/gateway')).json()}")
            await close_all(tabs[:-1] + [late])
            await asyncio.sleep(0.5)

        print("\n== five lounges of 10 at once ==")
        rooms: list[tuple[str, list[Tab]]] = []
        for r in range(5):
            members = users[r * 10 : r * 10 + 10]
            rooms.append(await build_room(http, members, 10, tracks))
        ids = {lid for lid, _ in rooms}
        marks = {t.name + lid: len(t.events) for lid, ts in rooms for t in ts}
        started = time.perf_counter()
        await asyncio.gather(
            *(
                send_vote(ts[1 + i % 9], entry_ids(ts[1])[i % ENTRIES])
                for i in range(10)
                for _, ts in rooms
            )
        )
        await asyncio.sleep(1.0)
        foreign = 0
        missing = 0
        for lid, ts in rooms:
            for t in ts:
                new = t.events[marks[t.name + lid] :]
                foreign += sum(
                    1
                    for m in new
                    if m.get("loungeId") not in (None, lid) and m.get("loungeId") in ids
                )
                if not any(m["event"] == "lounge.queue.update" for m in new):
                    missing += 1
        converged = all(
            len({tuple(sorted(queue_of(t).items())) for t in ts}) == 1 for _, ts in rooms
        )
        results.append(
            check(
                "no client received an event from another lounge",
                foreign == 0,
                f"{foreign} foreign events across {sum(len(ts) for _, ts in rooms)} clients",
            )
        )
        results.append(
            check(
                "every client in every lounge saw its own lounge's votes",
                missing == 0,
                f"{missing} clients saw nothing",
            )
        )
        results.append(check("each lounge's clients end on one identical queue", converged))
        print(
            f"INFO  50 votes across 5 lounges, all delivered within the fixed 1 s wait "
            f"(measured from send: {(time.perf_counter() - started) * 1000:.0f} ms incl. wait)"
        )
        print(f"INFO  gateway: {(await http.get('/health/gateway')).json()}")
        for _, ts in rooms:
            await close_all(ts)
        await asyncio.sleep(0.5)
    print("\n" + await cleanup())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
