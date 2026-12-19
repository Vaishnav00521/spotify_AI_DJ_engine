from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import websockets

BASE = os.environ.get("TARGET_HTTP", "http://127.0.0.1:8001")
WS = BASE.replace("http", "ws", 1)
API = f"{BASE}/api/v1"
LOG = os.environ.get("TARGET_LOG", "/tmp/sec_uvicorn.log")
GOOD_ORIGIN = "http://localhost:5173"
ACCOUNTS = {
    "host": ("host@example.com", "SEED_HOST_PASSWORD"),
    "codj": ("codj@example.com", "SEED_CODJ_PASSWORD"),
    "listener": ("listener@example.com", "SEED_LISTENER_PASSWORD"),
}


def say(name: str, outcome: str) -> None:
    print(f"{name}: {outcome}", flush=True)


def redact(text: str) -> str:
    text = re.sub(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", lambda m: "…" + m.group(0)[-4:], text)
    return re.sub(r"(token=)[^&\s\"]+", lambda m: m.group(1) + "…" + m.group(0)[-4:], text)


def log_count(needle: str) -> int:
    try:
        return open(LOG, encoding="utf-8", errors="replace").read().count(needle)
    except FileNotFoundError:
        return -1


class Sock:
    def __init__(self, ws) -> None:
        self.ws = ws
        self.msgs: list[dict] = []
        self.mark = 0
        self.task = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                try:
                    self.msgs.append(json.loads(raw))
                except ValueError:
                    pass
        except websockets.ConnectionClosed:
            pass

    @property
    def open(self) -> bool:
        return self.ws.state.name == "OPEN"

    def take(self) -> list[dict]:
        fresh, self.mark = self.msgs[self.mark :], len(self.msgs)
        return fresh

    async def send(self, event: str, payload: dict, cid: str | None = None) -> str:
        cid = cid or uuid.uuid4().hex[:12]
        await self.ws.send(json.dumps({"event": event, "payload": payload, "clientMsgId": cid}))
        return cid

    async def call(self, event: str, payload: dict, wait: float = 3.0) -> dict:
        cid = await self.send(event, payload)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            for m in self.msgs:
                if m["event"] in ("lounge.ack", "lounge.error") and m["payload"].get("clientMsgId") == cid:
                    return {"ok": m["event"] == "lounge.ack", **m["payload"]}
            await asyncio.sleep(0.01)
        return {"ok": False, "code": "NO_ANSWER"}

    async def close(self) -> None:
        await self.ws.close()
        await asyncio.gather(self.task, return_exceptions=True)


async def login(http: httpx.AsyncClient, who: str) -> str:
    email, env = ACCOUNTS[who]
    r = await http.post(f"{API}/auth/login", data={"username": email, "password": os.environ[env]})
    r.raise_for_status()
    return r.json()["accessToken"]


async def raw_connect(lounge, token, *, session=None, origin=GOOD_ORIGIN, via="sub", max_size=2**25):
    query = f"?sessionId={session}" if session else ""
    if via == "query":
        query += ("&" if query else "?") + f"token={token}"
    subs = ["bearer", token] if (via == "sub" and token) else None
    return await websockets.connect(
        f"{WS}/ws/lounges/{lounge}{query}", subprotocols=subs, origin=origin,
        max_size=max_size, open_timeout=5, ping_interval=None,
    )  # fmt: skip


async def connect(lounge, token, **kw) -> Sock:
    sock = Sock(await raw_connect(lounge, token, **kw))
    await asyncio.sleep(0.15)
    return sock


async def outcome(lounge, token, **kw) -> str:
    try:
        ws = await raw_connect(lounge, token, **kw)
    except Exception as exc:
        return f"refused at HTTP level: {type(exc).__name__}"
    try:
        first = await asyncio.wait_for(ws.recv(), 3)
        return f"accepted, first event {json.loads(first)['event']}"
    except websockets.ConnectionClosed as closed:
        return f"closed {closed.rcvd.code if closed.rcvd else None} {closed.rcvd.reason if closed.rcvd else ''}".strip()
    except TimeoutError:
        return "accepted, silent"
    finally:
        await ws.close()


async def health_latency(http, seconds, out) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.perf_counter()
        try:
            await http.get(f"{API}/health", timeout=10)
            out.append((time.perf_counter() - t0) * 1000)
        except Exception:
            out.append(10_000.0)
        await asyncio.sleep(0.05)


def pct(values, q) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * q))] if ordered else float("nan")


async def main() -> int:
    async with httpx.AsyncClient(timeout=20) as http:
        tok = {who: await login(http, who) for who in ACCOUNTS}
        hdr = {k: {"Authorization": f"Bearer {v}"} for k, v in tok.items()}
        r = await http.post(f"{API}/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "WS abuse"}, headers=hdr["host"])
        lounge, code = r.json()["loungeId"], r.json()["inviteCode"]
        for who in ("codj", "listener"):
            await http.post(f"{API}/lounges/join", json={"inviteCode": code}, headers=hdr[who])
        other = (await http.post(f"{API}/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "Other"}, headers=hdr["host"])).json()["loungeId"]
        await http.post(f"{API}/lounges/{lounge}/start", headers=hdr["host"])

        claims = jwt.decode(tok["listener"], options={"verify_signature": False})
        wrong = jwt.encode(claims, "not-the-secret-" + "k" * 40, algorithm="HS256")
        none_alg = jwt.encode(claims, "", algorithm="none")
        expired = jwt.encode({**claims, "exp": int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())}, os.environ["JWT_SECRET"], algorithm="HS256")
        say("handshake: no token", await outcome(lounge, None))
        say("handshake: garbage token", await outcome(lounge, "not-a-jwt"))
        say("handshake: wrong signature", await outcome(lounge, wrong))
        say("handshake: alg none", await outcome(lounge, none_alg))
        say("handshake: expired (correctly signed)", await outcome(lounge, expired))
        say("handshake: valid token, foreign Origin", await outcome(lounge, tok["listener"], origin="https://evil.example"))
        say("handshake: valid token, no Origin header", await outcome(lounge, tok["listener"], origin=None))
        say("handshake: valid token, frontend Origin", await outcome(lounge, tok["listener"]))
        say("handshake: member of another lounge only", await outcome(other, tok["listener"]))
        say("handshake: bad sessionId", await outcome(lounge, tok["listener"], session="../../x"))
        before = log_count("token=")
        say("handshake: token in query string", await outcome(lounge, tok["listener"], via="query"))
        hits = [ln for ln in open(LOG, encoding="utf-8", errors="replace") if "token=" in ln]
        say("server log lines containing 'token=' (before / after the query-token connect)", f"{before} / {len(hits)}; last: {redact(hits[-1].strip())[:150] if hits else 'none'}")

        host = await connect(lounge, tok["host"], session=uuid.uuid4().hex)
        listener = await connect(lounge, tok["listener"], session=uuid.uuid4().hex)
        codj = await connect(lounge, tok["codj"], session=uuid.uuid4().hex)
        codj_id = jwt.decode(tok["codj"], options={"verify_signature": False})["sub"]
        say("host promotes the second account to co-DJ", str((await host.call("lounge.mod.set_co_dj", {"userId": codj_id, "isCoDj": True}))["ok"]))

        base = log_count('"handler_failed"')
        for label, size in (("16 KiB + 1", 16 * 1024 + 1), ("64 KiB", 64 * 1024), ("1 MiB", 2**20), ("5 MiB", 5 * 2**20)):
            listener.take()
            t0 = time.perf_counter()
            try:
                await listener.ws.send("x" * size)
                while not listener.take() and listener.open and time.perf_counter() - t0 < 5:
                    await asyncio.sleep(0.005)
                if listener.open:
                    say(f"frame {label}", f"answered in {(time.perf_counter() - t0) * 1000:.0f} ms, socket open=True; errors {[m['payload'].get('code') for m in listener.msgs if m['event'] == 'lounge.error'][-1:]}")
                else:
                    say(f"frame {label}", f"server closed the socket with {listener.ws.close_code} after {(time.perf_counter() - t0) * 1000:.0f} ms")
            except websockets.exceptions.ConnectionClosed as exc:
                say(f"frame {label}", f"server closed the socket with {exc.rcvd.code if exc.rcvd else 'no code'} after {(time.perf_counter() - t0) * 1000:.0f} ms")
            if not listener.open:
                listener = await connect(lounge, tok["listener"], session=uuid.uuid4().hex)
        try:
            big = await raw_connect(lounge, tok["listener"], session=uuid.uuid4().hex, max_size=None)
            await asyncio.wait_for(big.recv(), 3)
            t0 = time.perf_counter()
            await big.send("x" * (17 * 2**20))
            await asyncio.wait_for(big.wait_closed(), 10)
            say("frame 17 MiB", f"server closed with {big.close_code} after {(time.perf_counter() - t0) * 1000:.0f} ms")
        except Exception as exc:
            say("frame 17 MiB", f"{type(exc).__name__}: {exc}"[:150])
        for label, raw in (("not json", "{nope"), ("array", "[1,2]"), ("deep nesting 16000", "[" * 16000), ("deep nesting inside payload", '{"event":"lounge.sync.ping","payload":' + "[" * 7000 + "]" * 7000 + "}")):
            listener.take()
            await listener.ws.send(raw)
            await asyncio.sleep(0.5)
            say(f"malformed: {label}", f"{[m['payload'].get('code') for m in listener.take() if m['event'] == 'lounge.error']}")
        say("log lines 'handler_failed' added by the malformed frames", str(log_count('"handler_failed"') - base))
        say("room still serves a chat message afterwards", str((await listener.call("lounge.chat.send", {"body": "still here"}))["ok"]))

        floods = (
            ("300 pings with alternating rttMs", "lounge.sync.ping", lambda i: {"clientSentAt": i, "rttMs": 50 if i % 2 else 500}, "listener"),
            ("300 track.like toggles", "lounge.track.like", lambda i: {"trackId": "t_2001", "liked": bool(i % 2)}, "listener"),
            ("300 queue.remove for an unknown entry (co-DJ)", "lounge.queue.remove", lambda i: {"entryId": "e_none"}, "codj"),
        )
        for label, event, payload_of, who in floods:
            sock = {"listener": listener, "codj": codj}[who]
            lat: list[float] = []
            host.take()
            sock.take()
            probe = asyncio.create_task(health_latency(http, 4.0, lat))
            t0 = time.perf_counter()
            for i in range(300):
                await sock.send(event, payload_of(i), cid=f"f{i}")
                if i % 20 == 19:
                    await asyncio.sleep(0)
            sent_in = time.perf_counter() - t0
            await asyncio.sleep(2.0)
            await probe
            answered = [m for m in sock.take() if m["event"] in ("lounge.ack", "lounge.error")]
            limited = [m for m in answered if m["event"] == "lounge.error" and m["payload"].get("code") == "RATE_LIMITED"]
            quality = [m for m in host.take() if m["event"] == "lounge.presence.update" and m["payload"].get("action") == "quality"]
            say(label, f"sent in {sent_in:.2f}s; answered {len(answered)}; RATE_LIMITED {len(limited)}; sender still open={sock.open}; host received {len(quality)} quality broadcasts; /health p50 {pct(lat, .5):.0f} ms p99 {pct(lat, .99):.0f} ms (n={len(lat)})")
            if not sock.open:
                fresh = await connect(lounge, tok[who], session=uuid.uuid4().hex)
                listener, codj = (fresh, codj) if who == "listener" else (listener, fresh)
        if not host.open:
            host = await connect(lounge, tok["host"], session=uuid.uuid4().hex)

        extras: list[Sock] = []
        refused = 0
        for _ in range(60):
            try:
                extras.append(await connect(lounge, tok["listener"], session=uuid.uuid4().hex))
            except Exception:
                refused += 1
        await asyncio.sleep(0.5)
        say("60 simultaneous sockets for one account", f"opened {len(extras)}, refused {refused}, open now {sum(s.open for s in extras)}")
        await host.call("lounge.chat.send", {"body": "fan-out probe"})
        await asyncio.sleep(0.5)
        say("fan-out: chat messages received by each of the extra sockets", str(sorted({sum(m['event'] == 'lounge.chat.message' for m in s.msgs) for s in extras})))
        for s in extras:
            await s.close()
        say("the account's first socket after the flood", f"open={listener.open}, close code {listener.ws.close_code}")

        same = uuid.uuid4().hex
        a, b = await connect(lounge, tok["listener"], session=same), await connect(lounge, tok["codj"], session=same)
        denied = await a.call("lounge.queue.add", {"trackId": "t_2002"})
        say("same sessionId used by a listener and a co-DJ", f"both open={a.open and b.open}; listener's queue.add answered {denied.get('code')}")
        await a.close()
        await b.close()

        entry = (await codj.call("lounge.queue.add", {"trackId": "t_2002"})).get("entryId")
        socks = [await connect(lounge, tok["listener"], session=uuid.uuid4().hex) for _ in range(5)]
        await asyncio.gather(*[s.send("lounge.queue.vote", {"entryId": entry}, cid=f"v{i}-{n}") for i, s in enumerate(socks) for n in range(10)])
        await asyncio.sleep(1.5)
        queue = (await http.get(f"{API}/lounges/{lounge}/queue", headers=hdr["host"])).json()["queue"]
        say("50 concurrent vote toggles by one account over 5 sockets", f"vote count on the entry: {[e.get('voteCount', e.get('votes')) for e in queue if e.get('entryId') == entry]} (must be 0 or 1)")
        for s in socks:
            await s.close()

        errors_before = log_count('"INTERNAL"')
        for _ in range(15):
            await host.close()
            host = await connect(lounge, tok["host"], session=uuid.uuid4().hex)
        await asyncio.sleep(0.5)
        snap = next(m for m in host.msgs if m["event"] == "lounge.state.snapshot")["payload"]
        status = [m["payload"].get("state") for m in host.msgs if m["event"] == "lounge.host.status"]
        say("15 host disconnect and reconnect cycles", f"host entries in the snapshot {[p['loungeRole'] for p in snap['participants']].count('host')}; last host status {status[-1:] or snap['host']['state']}")
        say("INTERNAL errors added to the log since the race test began", str(log_count('"INTERNAL"') - errors_before))

        compat = [x["trackId"] for x in (await http.get(f"{API}/tracks/t_2001/compatible?limit=4", headers=hdr["host"])).json()["items"]]
        if not listener.open:
            listener = await connect(lounge, tok["listener"], session=uuid.uuid4().hex)
        host.take()
        first = await listener.call("lounge.soundclash.submit", {"trackId": compat[0]})
        second = await codj.call("lounge.soundclash.submit", {"trackId": compat[1]})
        await asyncio.sleep(0.5)
        opened = [m for m in host.take() if m["event"] == "lounge.soundclash.open"]
        say("battle opened by two submissions", f"submit answers {first.get('code', 'ok')} / {second.get('code', 'ok')}; open events seen {len(opened)}")
        if opened:
            battle = opened[0]["payload"]["battleId"]
            voters = [await connect(lounge, tok["listener"], session=uuid.uuid4().hex) for _ in range(5)]
            jobs = [s.send("lounge.soundclash.vote", {"battleId": battle, "trackId": compat[n % 2]}, cid=f"b{i}-{n}") for i, s in enumerate(voters) for n in range(8)]
            jobs.append(codj.send("lounge.soundclash.force_resolve", {"battleId": battle}))
            jobs += [s.send("lounge.soundclash.vote", {"battleId": battle, "trackId": compat[0]}, cid=f"late{i}") for i, s in enumerate(voters)]
            await asyncio.gather(*jobs)
            await asyncio.sleep(2.0)
            resolved = [m for m in host.take() if m["event"] == "lounge.soundclash.resolved"]
            codes = {}
            for s in voters:
                for m in s.msgs:
                    if m["event"] == "lounge.error":
                        codes[m["payload"]["code"]] = codes.get(m["payload"]["code"], 0) + 1
            say("40 concurrent battle votes racing a force-resolve", f"resolved events at the host {len(resolved)} (must be 1); vote answers by error code {codes}; INTERNAL in log {log_count(chr(34) + 'INTERNAL' + chr(34)) - errors_before}")
            for s in voters:
                await s.close()

        for s in (host, listener, codj):
            if s.open:
                await s.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
