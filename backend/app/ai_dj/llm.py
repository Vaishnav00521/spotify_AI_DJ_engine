from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

MAX_BACKOFF_SECONDS = 300.0
DEFAULT_BACKOFF_SECONDS = 30.0


class LLMFailure(Exception):
    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind


class LLMClient(Protocol):
    async def structured(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        max_tokens: int,
        timeout_seconds: float,
    ) -> dict[str, Any]: ...


class OpenAICompatClient:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
        )
        self._clock = clock
        self._extra = extra_body or {}
        self._blocked_until = 0.0

    async def structured(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        max_tokens: int,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        if self._clock() < self._blocked_until:
            raise LLMFailure("rate_limited_backoff")
        guided = (
            f"{system}\n\nReply with one JSON object and nothing else. It must match this "
            f"JSON Schema:\n{json.dumps(schema)}"
        )
        base = {
            "model": model,
            "messages": [{"role": "system", "content": guided}, {"role": "user", "content": user}],
            "max_tokens": max(max_tokens, 1024),
        }
        attempts = [
            {**base, **self._extra, "response_format": {"type": "json_object"}},
            base,
        ]
        response: httpx.Response | None = None
        for index, payload in enumerate(attempts):
            response = await self._post(payload, timeout_seconds)
            if response.status_code != 400 or index == len(attempts) - 1:
                break
        assert response is not None
        return self._read(response)

    async def _post(self, payload: dict[str, Any], timeout_seconds: float) -> httpx.Response:
        try:
            return await self._http.post("/chat/completions", json=payload, timeout=timeout_seconds)
        except httpx.TimeoutException as exc:
            raise LLMFailure("timeout") from exc
        except httpx.HTTPError as exc:
            raise LLMFailure("server", type(exc).__name__) from exc

    def _read(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code in (401, 403):
            raise LLMFailure("auth", _message(response))
        if response.status_code == 429:
            wait = _retry_after(response)
            self._blocked_until = self._clock() + wait
            raise LLMFailure("rate_limited", f"retry in {wait:.0f}s")
        if response.status_code >= 400:
            raise LLMFailure("server", f"{response.status_code} {_message(response)}")
        try:
            body = response.json()
            choice = body["choices"][0]
            text = choice["message"]["content"]
            finish = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMFailure("invalid", "unexpected response shape") from exc
        if finish == "length":
            raise LLMFailure("truncated")
        if finish == "content_filter":
            raise LLMFailure("refusal")
        if not isinstance(text, str):
            raise LLMFailure("invalid", "no text")
        try:
            data = json.loads(_strip_fence(text))
        except json.JSONDecodeError as exc:
            raise LLMFailure("invalid", "not JSON") from exc
        if not isinstance(data, dict):
            raise LLMFailure("invalid", "not an object")
        return data

    async def models(self) -> list[str]:
        response = await self._http.get("/models", timeout=20.0)
        if response.status_code >= 400:
            raise LLMFailure("server", f"{response.status_code} {_message(response)}")
        body = response.json()
        items = body.get("data") or body.get("models") or []
        return sorted(str(item.get("id") or item.get("name")) for item in items)

    async def aclose(self) -> None:
        await self._http.aclose()


def _strip_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        stripped = stripped.rsplit("```", 1)[0]
    return stripped.strip()


def _message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:120]
    if isinstance(body, list) and body:
        body = body[0]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", ""))[:160]
    return str(error or "")[:160]


def _retry_after(response: httpx.Response) -> float:
    try:
        raw = float(response.headers.get("retry-after", DEFAULT_BACKOFF_SECONDS))
    except ValueError:
        return DEFAULT_BACKOFF_SECONDS
    return max(1.0, min(MAX_BACKOFF_SECONDS, raw))


def build_client(
    api_key: str | None, base_url: str, model: str, provider: str = "gemini"
) -> LLMClient | None:
    if not api_key:
        return None
    extra = {"reasoning_effort": "none"} if provider == "gemini" and "2.5-flash" in model else None
    return OpenAICompatClient(api_key=api_key, base_url=base_url, extra_body=extra)
