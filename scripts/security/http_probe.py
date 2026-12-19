from __future__ import annotations

import asyncio
import os
import re
import socket
import sys
import threading
import time
import uuid

import httpx

BASE = os.environ.get("TARGET_HTTP", "http://127.0.0.1:8001")
API = f"{BASE}/api/v1"
LOG = os.environ.get("TARGET_LOG", "/tmp/sec_uvicorn.log")
HOST, PORT = BASE.split("//")[1].split(":")[0], int(BASE.rsplit(":", 1)[1])


def say(name: str, outcome: str) -> None:
    print(f"{name}: {outcome}", flush=True)


def pct(values, q) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * q))] if ordered else float("nan")


def raw_get(path: str) -> str:
    with socket.create_connection((HOST, PORT), timeout=5) as s:
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: {HOST}\r\nConnection: close\r\n\r\n".encode())
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    head = data.split(b"\r\n", 1)[0].decode(errors="replace")
    body = data.split(b"\r\n\r\n", 1)[-1]
    leaked = any(m in body for m in (b"root:", b"JWT_SECRET", b"DATABASE_URL", b"/bin/"))
    return f"{head} body {len(body)} bytes, leaks secrets or system files: {leaked}"


def uvicorn_pid() -> int | None:
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                cmd = open(f"/proc/{entry}/cmdline", "rb").read().decode(errors="replace")
            except OSError:
                continue
            if "uvicorn" in cmd and "8001" in cmd:
                return int(entry)
    return None


def rss_kb(pid: int) -> int:
    for line in open(f"/proc/{pid}/status"):
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    return -1


async def main() -> int:
    async with httpx.AsyncClient(timeout=60, base_url=BASE) as http:
        r = await http.get("/api/v1/health")
        wanted = ("content-security-policy", "x-frame-options", "referrer-policy", "permissions-policy", "strict-transport-security", "x-content-type-options", "cache-control", "server")
        say("response headers on /api/v1/health", ", ".join(f"{k}={'present' if k in r.headers else 'ABSENT'}" for k in wanted))
        say("server header value", r.headers.get("server", "none"))
        for path in ("/docs", "/redoc", "/openapi.json"):
            g = await http.get(path)
            say(f"GET {path} without credentials", f"{g.status_code}, {len(g.content)} bytes")
        g = await http.get("/api/v1/health/gateway")
        say("GET /health/gateway without credentials", f"{g.status_code} keys {sorted(g.json())}")
        for label, resp in (
            ("unknown path", await http.get("/api/v1/nope")),
            ("wrong method", await http.put("/api/v1/health")),
            ("invalid body", await http.post("/api/v1/auth/register", json={"email": 1})),
            ("no credentials", await http.get("/api/v1/users/me")),
        ):
            say(f"error shape for {label}", f"{resp.status_code} {sorted(resp.json())} {sorted(resp.json().get('error', {}))}")
        for origin in ("http://localhost:5173", "https://evil.example", "null"):
            p = await http.options("/api/v1/users/me", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
            say(f"CORS preflight from {origin}", f"{p.status_code} allow-origin={p.headers.get('access-control-allow-origin')} credentials={p.headers.get('access-control-allow-credentials')}")
        say("TRACE /api/v1/health", str((await http.request("TRACE", "/api/v1/health")).status_code))

        codes = []
        for i in range(14):
            resp = await http.post("/api/v1/auth/login", data={"username": "spoof@example.com", "password": "wrong-password-1"}, headers={"X-Forwarded-For": f"203.0.113.{i + 1}"})
            codes.append(resp.status_code)
        say("14 logins for one email with a different X-Forwarded-For each", f"{codes} (a 429 at attempt 11 means the header is ignored)")

        admin = (await http.post("/api/v1/auth/login", data={"username": "admin@example.com", "password": os.environ["SEED_ADMIN_PASSWORD"]})).json()["accessToken"]
        listener = (await http.post("/api/v1/auth/login", data={"username": "listener@example.com", "password": os.environ["SEED_LISTENER_PASSWORD"]})).json()["accessToken"]
        ah, lh = {"Authorization": f"Bearer {admin}"}, {"Authorization": f"Bearer {listener}"}
        host_h = {"Authorization": "Bearer " + (await http.post("/api/v1/auth/login", data={"username": "host@example.com", "password": os.environ["SEED_HOST_PASSWORD"]})).json()["accessToken"]}

        lat: list[float] = []
        stop = asyncio.Event()

        async def probe() -> None:
            async with httpx.AsyncClient(timeout=30, base_url=BASE) as p:
                while not stop.is_set():
                    t0 = time.perf_counter()
                    await p.get("/api/v1/health")
                    lat.append((time.perf_counter() - t0) * 1000)
                    await asyncio.sleep(0.05)

        probe_task = asyncio.create_task(probe())
        await asyncio.sleep(1)
        quiet = list(lat)
        lat.clear()
        t0 = time.perf_counter()
        results = await asyncio.gather(*[http.post("/api/v1/auth/login", data={"username": f"nobody{uuid.uuid4().hex[:8]}@example.com", "password": "wrong-password-1"}) for _ in range(60)])
        took = time.perf_counter() - t0
        stop.set()
        await probe_task
        hist: dict[int, int] = {}
        for x in results:
            hist[x.status_code] = hist.get(x.status_code, 0) + 1
        say("60 concurrent logins for 60 different emails", f"status counts {hist}; took {took:.1f}s; /health p50 {pct(quiet, .5):.0f} ms idle vs p50 {pct(lat, .5):.0f} ms p99 {pct(lat, .99):.0f} ms during")

        join_codes = []
        for n in range(14):
            resp = await http.post("/api/v1/lounges/join", json={"inviteCode": f"SP-{'ABCDEFGHJK'[n % 10]}{'MNPQRSTUVW'[n % 10]}22"}, headers=lh)
            join_codes.append(resp.status_code)
        say("14 wrong invite codes by one account", str(join_codes))

        pid = uvicorn_pid()
        small = b"OggS" + b"\x00" * 1000
        for label, size in (("30 MB", 30 * 2**20),):
            body = b"OggS" + b"\x00" * size
            peak = {"disk": 0}
            done = threading.Event()

            def watch() -> None:
                while not done.is_set():
                    total = 0
                    for name in os.listdir("/tmp"):
                        if name.startswith("tmp"):
                            try:
                                total += os.path.getsize(os.path.join("/tmp", name))
                            except OSError:
                                pass
                    peak["disk"] = max(peak["disk"], total)
                    time.sleep(0.01)

            threading.Thread(target=watch, daemon=True).start()
            hwm_before = rss_kb(pid) if pid else -1
            t0 = time.perf_counter()
            anon = await http.post("/api/v1/admin/tracks/t_2001/audio", files={"file": ("a.ogg", body, "audio/ogg")})
            t_anon = time.perf_counter() - t0
            t0 = time.perf_counter()
            fast = await http.post("/api/v1/admin/tracks/t_2001/audio", content=small, headers={"Content-Type": "audio/ogg"})
            t_fast = time.perf_counter() - t0
            t0 = time.perf_counter()
            non_admin = await http.post("/api/v1/admin/tracks/t_2001/audio", files={"file": ("a.ogg", body, "audio/ogg")}, headers=lh)
            t_user = time.perf_counter() - t0
            done.set()
            say(f"unauthenticated {label} multipart upload to the admin audio route", f"{anon.status_code} after {t_anon:.2f}s (a 1 KB non-multipart request is answered in {t_fast * 1000:.0f} ms); peak temp-file bytes on disk during the request {peak['disk'] / 2**20:.1f} MiB; server peak RSS {hwm_before} -> {rss_kb(pid) if pid else -1} kB")
            say(f"listener-role {label} multipart upload to the admin audio route", f"{non_admin.status_code} after {t_user:.2f}s")
        cover = await http.post("/api/v1/admin/tracks/t_2001/cover", files={"file": ("c.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * (6 * 2**20), "image/png")})
        say("unauthenticated 6 MB multipart upload to the admin cover route", f"{cover.status_code}")

        made = (await http.post("/api/v1/lounges", json={"seedTrackId": "t_2001", "vibeProfile": "start race"}, headers=host_h)).json()
        starts = await asyncio.gather(*[http.post(f"/api/v1/lounges/{made['loungeId']}/start", headers=host_h) for _ in range(10)])
        hist = {}
        for x in starts:
            hist[x.status_code] = hist.get(x.status_code, 0) + 1
        say("10 simultaneous start calls on one scheduled lounge", f"status counts {hist}")
        before = (await http.get("/api/v1/health/gateway")).json()
        await asyncio.sleep(2)
        after = (await http.get("/api/v1/health/gateway")).json()
        say("gateway counters around the start race", f"activeRooms {before['activeRooms']} -> {after['activeRooms']}, lastTickAgeMs {after['lastTickAgeMs']}")

        for path in ("/media/../.env", "/media/%2e%2e/%2e%2e/etc/passwd", "/media//etc/passwd", "/media/tracks/..%2f..%2f.env", "/media/tracks/%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd", "/media/tracks/", "/media/", "/media/covers/../../app/config.py"):
            say(f"raw GET {path}", raw_get(path))

        text = open(LOG, encoding="utf-8", errors="replace").read()
        secrets = {}
        for line in open("/tmp/sec.env"):
            k, _, v = line.rstrip("\n").partition("=")
            if any(w in k for w in ("PASSWORD", "SECRET")) and len(v) >= 8:
                secrets[k] = v
        say("server log: occurrences of any secret or password from the test environment", str({k: text.count(v) for k, v in secrets.items()}))
        say("server log: occurrences of the wrong passwords that were typed", str(text.count("wrong-password-1")))
        say("server log: full JWTs outside a URL", str(len(re.findall(r'(?<!token=)eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}', text))))
        say("server log: lines with a 401 or 403 that name a user or lounge", str(sum(1 for ln in text.splitlines() if '"status": 40' in ln and ('"user_id"' in ln or '"lounge_id"' in ln))))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
