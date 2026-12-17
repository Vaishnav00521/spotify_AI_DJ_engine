from __future__ import annotations

import asyncio
import json
import os
import statistics
import time
import uuid

import httpx
import websockets

API = "http://localhost:8000/api/v1"
WS = "ws://localhost:8000/ws/lounges"
ORIGIN = "http://localhost:5173"
PASSWORD = "correct-horse-battery"  # noqa: S105


class Tab:
    def __init__(self, name: str, token: str, lounge_id: str) -> None:
        self.name, self.token, self.lounge_id = name, token, lounge_id
        self.ws: websockets.ClientConnection | None = None
        self.events: list[dict] = []
        self.closed: int | None = None
        self.started = 0.0
        self._reader: asyncio.Task | None = None
        self._waiters: list[tuple[str, asyncio.Future]] = []

    async def open(self) -> None:
        self.started = time.perf_counter()
        self.ws = await websockets.connect(
            f"{WS}/{self.lounge_id}?sessionId={uuid.uuid4().hex}",
            subprotocols=["bearer", self.token],
            origin=ORIGIN,
        )
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        assert self.ws
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                msg["_at"] = time.perf_counter()
                self.events.append(msg)
                for item in list(self._waiters):
                    event, fut = item
                    if msg["event"] == event and not fut.done():
                        fut.set_result(msg)
                        self._waiters.remove(item)
        except websockets.ConnectionClosed:
            pass
        self.closed = self.ws.close_code

    async def wait(self, event: str, within: float = 5.0) -> dict:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiters.append((event, fut))
        return await asyncio.wait_for(fut, within)

    async def call(self, event: str, payload: dict) -> dict:
        assert self.ws
        cid = uuid.uuid4().hex
        await self.ws.send(json.dumps({"event": event, "payload": payload, "clientMsgId": cid}))
        deadline = time.perf_counter() + 5
        while time.perf_counter() < deadline:
            for m in self.events:
                if (
                    m["event"] in ("lounge.ack", "lounge.error")
                    and m["payload"].get("clientMsgId") == cid
                ):
                    return m
            await asyncio.sleep(0.005)
        raise TimeoutError(event)

    def last_queue(self) -> list[tuple[str, int]]:
        for m in reversed(self.events):
            if m["event"] in ("lounge.queue.update", "lounge.state.snapshot"):
                return [(q["entryId"], q["voteCount"]) for q in m["payload"]["queue"]]
        return []


SEEDED = {
    "Host": ("host@example.com", "SEED_HOST_PASSWORD"),
    "Ava": ("codj@example.com", "SEED_CODJ_PASSWORD"),
    "Ben": ("listener@example.com", "SEED_LISTENER_PASSWORD"),
}


async def register(client: httpx.AsyncClient, name: str) -> tuple[str, str]:
    email, var = SEEDED[name]
    if os.environ.get(var):
        r = await client.post("/auth/login", data={"username": email, "password": os.environ[var]})
        if r.status_code == 200:
            return r.json()["user"]["id"], r.json()["accessToken"]
    email = f"live-{name}-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post(
        "/auth/register", json={"email": email, "password": PASSWORD, "displayName": name}
    )
    r.raise_for_status()
    return r.json()["user"]["id"], r.json()["accessToken"]


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{(' - ' + detail) if detail else ''}")
    return ok


async def main() -> int:
    results: list[bool] = []
    async with httpx.AsyncClient(base_url=API, timeout=10) as http:
        _, host_tok = await register(http, "Host")
        _, a_tok = await register(http, "Ava")
        _, b_tok = await register(http, "Ben")
        h = {"Authorization": f"Bearer {host_tok}"}
        created = await http.post(
            "/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "Live check"}, headers=h
        )
        created.raise_for_status()
        lounge_id, code = created.json()["loungeId"], created.json()["inviteCode"]
        for tok in (a_tok, b_tok):
            (
                await http.post(
                    "/lounges/join",
                    json={"inviteCode": code},
                    headers={"Authorization": f"Bearer {tok}"},
                )
            ).raise_for_status()

        host, ava, ben = (
            Tab("host", host_tok, lounge_id),
            Tab("ava", a_tok, lounge_id),
            Tab("ben", b_tok, lounge_id),
        )
        for t in (host, ava, ben):
            await t.open()
            await asyncio.sleep(0.15)
        await asyncio.sleep(0.4)
        results.append(
            check(
                "every tab gets a snapshot first",
                all(t.events[0]["event"] == "lounge.state.snapshot" for t in (host, ava, ben)),
            )
        )
        counts = [
            [m for m in t.events if m["event"] == "lounge.presence.update"][-1]["payload"][
                "participantCount"
            ]
            for t in (host, ava, ben)
        ]
        first = [
            len(
                next(m for m in t.events if m["event"] == "lounge.state.snapshot")["payload"][
                    "participants"
                ]
            )
            for t in (host, ava, ben)
        ]
        snapshot_ms = [
            (next(m for m in t.events if m["event"] == "lounge.state.snapshot")["_at"] - t.started)
            * 1000
            for t in (host, ava, ben)
        ]
        print(f"INFO  connect -> first snapshot: {[round(x, 1) for x in snapshot_ms]} ms")
        results.append(
            check(
                "snapshot arrives in under 2 s",
                max(snapshot_ms) < 2000,
                f"max {max(snapshot_ms):.1f} ms",
            )
        )
        print(f"INFO  people listed in each tab's own snapshot (joined in order): {first}")
        results.append(
            check(
                "each tab's snapshot lists everyone already here, itself included",
                first == [1, 2, 3],
                str(first),
            )
        )
        results.append(
            check("every tab is told there are 3 people", counts == [3, 3, 3], str(counts))
        )

        waiting = [asyncio.create_task(t.wait("lounge.queue.update")) for t in (host, ava, ben)]
        (await http.post(f"/lounges/{lounge_id}/start", headers=h)).raise_for_status()
        await asyncio.gather(*waiting)
        versions = {
            t.name: [
                m["payload"]["stateVersion"]
                for m in t.events
                if m["event"] == "lounge.queue.update"
            ][-1]
            for t in (host, ava, ben)
        }
        results.append(
            check(
                "start reaches every tab with the same stateVersion",
                len(set(versions.values())) == 1,
                str(versions),
            )
        )
        np = [
            m["payload"]["nowPlaying"] for m in host.events if m["event"] == "lounge.queue.update"
        ][-1]
        results.append(
            check(
                "the seed track is playing, started by the server",
                np["trackId"] == "t_2001" and np["startedAt"] > 0,
            )
        )

        for track in ("t_2003", "t_2022", "t_2017"):
            ack = await host.call("lounge.queue.add", {"trackId": track})
            results.append(check(f"host adds {track}", ack["event"] == "lounge.ack"))
        await asyncio.sleep(0.3)
        order = [host.last_queue(), ava.last_queue(), ben.last_queue()]
        results.append(
            check(
                "all tabs show the same queue after adds",
                order[0] == order[1] == order[2],
                str(order[0]),
            )
        )

        ids = [e for e, _ in order[0]]
        denied = await ava.call("lounge.queue.promote", {"entryId": ids[-1]})
        results.append(
            check(
                "a listener cannot promote (FORBIDDEN)",
                denied["event"] == "lounge.error" and denied["payload"]["code"] == "FORBIDDEN",
            )
        )

        r1, r2 = await asyncio.gather(
            ava.call("lounge.queue.vote", {"entryId": ids[2]}),
            ben.call("lounge.queue.vote", {"entryId": ids[2]}),
        )
        await host.call("lounge.queue.vote", {"entryId": ids[1]})
        await asyncio.sleep(0.4)
        final = [host.last_queue(), ava.last_queue(), ben.last_queue()]
        results.append(
            check(
                "concurrent votes converge: identical order and counts on every tab",
                final[0] == final[1] == final[2],
                str(final[0]),
            )
        )
        counts = dict(final[0])
        results.append(
            check(
                "both votes counted, once each",
                counts[ids[2]] == 2 and counts[ids[1]] == 1,
                str(counts),
            )
        )
        results.append(check("most-voted entry is first", final[0][0][0] == ids[2]))
        again = await ava.call("lounge.queue.vote", {"entryId": ids[2]})
        results.append(
            check("voting again takes the vote back", again["payload"].get("voted") is False)
        )

        latencies: list[float] = []
        tabs = [ava, host, ben]
        for i in range(30):
            voter, watcher = tabs[i % 3], tabs[(i + 1) % 3]
            entry = ids[i % len(ids)]
            before = len([m for m in watcher.events if m["event"] == "lounge.queue.update"])
            t0 = time.perf_counter()
            assert voter.ws
            await voter.ws.send(
                json.dumps(
                    {
                        "event": "lounge.queue.vote",
                        "payload": {"entryId": entry},
                        "clientMsgId": uuid.uuid4().hex,
                    }
                )
            )
            while len([m for m in watcher.events if m["event"] == "lounge.queue.update"]) == before:
                await asyncio.sleep(0.001)
                if time.perf_counter() - t0 > 3:
                    raise TimeoutError("no broadcast")
            latencies.append((time.perf_counter() - t0) * 1000)
            await asyncio.sleep(0.2)
        latencies.sort()
        p50, p95 = statistics.median(latencies), latencies[int(len(latencies) * 0.95) - 1]
        print(
            f"INFO  vote -> other tab, 30 votes: p50={p50:.1f} ms  p95={p95:.1f} ms  max={latencies[-1]:.1f} ms (localhost, Docker on Windows)"
        )
        results.append(check("p95 vote-to-broadcast is under 500 ms", p95 < 500, f"{p95:.1f} ms"))

        stats = (await http.get("/health/gateway")).json()
        results.append(
            check(
                "gateway health shows the room and 3 sockets",
                stats["activeRooms"] >= 1 and stats["sockets"] >= 3,
                str(stats),
            )
        )

        (await http.post(f"/lounges/{lounge_id}/end", headers=h)).raise_for_status()
        await asyncio.sleep(0.6)
        results.append(
            check(
                "ending closes every socket with 4410",
                all(t.closed == 4410 for t in (host, ava, ben)),
                str([t.closed for t in (host, ava, ben)]),
            )
        )

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
