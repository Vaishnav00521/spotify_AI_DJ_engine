import hmac
import ipaddress
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request

from app.config import Settings
from app.errors import AppError

_MAX_KEYS = 10_000


class SlidingWindowLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        enabled: bool = True,
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._enabled = enabled
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: str) -> int:
        if not self._enabled:
            return 0
        now = self._clock()
        hits = self._prune(key, now)
        if len(hits) < self.limit:
            return 0
        return max(1, int(hits[0] + self.window - now) + 1)

    def hit(self, key: str) -> int:
        if not self._enabled:
            return 0
        wait = self.retry_after(key)
        if wait:
            return wait
        if len(self._hits) >= _MAX_KEYS:
            self._evict_idle()
            while len(self._hits) >= _MAX_KEYS:
                del self._hits[next(iter(self._hits))]
        self._hits[key].append(self._clock())
        return 0

    def release(self, key: str) -> None:
        hits = self._hits.get(key)
        if hits:
            hits.pop()
        if hits is not None and not hits:
            del self._hits[key]

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)

    def _evict_idle(self) -> None:
        now = self._clock()
        for key in list(self._hits):
            if not self._prune(key, now):
                del self._hits[key]

    def enforce(self, key: str, message: str = "Too many attempts. Try again later.") -> None:
        wait = self.hit(key)
        if wait:
            raise AppError(429, "RATE_LIMITED", message, headers={"Retry-After": str(wait)})


class Limiters:
    def __init__(self, settings: Settings, clock: Callable[[], float] = time.monotonic) -> None:
        on = settings.rate_limit_enabled
        self.login = SlidingWindowLimiter(10, 15 * 60, clock, on)
        self.login_ip = SlidingWindowLimiter(30, 15 * 60, clock, on)
        self.register = SlidingWindowLimiter(5, 60 * 60, clock, on)
        self.password_reset = SlidingWindowLimiter(10, 15 * 60, clock, on)
        self.join = SlidingWindowLimiter(10, 60, clock, on)
        self.join_ip = SlidingWindowLimiter(20, 60 * 60, clock, on)
        self.segue = SlidingWindowLimiter(20, 60, clock, on)
        self.create_lounge = SlidingWindowLimiter(10, 60 * 60, clock, on)


EDGE_HEADER = "x-aidj-edge"


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _forwarded_for(request: Request) -> list[str]:
    joined = ",".join(request.headers.getlist("x-forwarded-for"))
    return [part.strip() for part in joined.split(",") if part.strip()]


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    settings: Settings = request.app.state.settings
    secret = settings.edge_shared_secret
    if secret is not None:
        presented = request.headers.get(EDGE_HEADER, "")
        if hmac.compare_digest(presented.encode(), secret.get_secret_value().encode()):
            real = _valid_ip(request.headers.get("x-real-ip", ""))
            if real is None:
                entries = _forwarded_for(request)
                real = _valid_ip(entries[0]) if entries else None
            if real is not None:
                return real
    hops = settings.trusted_proxy_hops
    if hops:
        entries = _forwarded_for(request)
        if len(entries) >= hops:
            chosen = _valid_ip(entries[-hops])
            if chosen is not None:
                return chosen
    return peer
