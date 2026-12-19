from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai_dj.llm import LLMClient, LLMFailure, build_client

PRESETS: dict[str, tuple[str, str]] = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
}
DEFAULT_INTERVAL_SECONDS = 6.5
MAX_RETRY_WAIT_SECONDS = 60.0

Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Choice:
    client: LLMClient
    provider: str
    model: str
    is_claude: bool


class OpenAICompatClient:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        min_interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = asyncio.sleep,
        extra_body: dict[str, Any] | None = None,
        pace_calls: bool = True,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
        )
        self._interval = min_interval_seconds
        self._clock = clock
        self._sleep = sleep
        self._extra = extra_body or {}
        self._last_call: float | None = None
        self._pace_calls = pace_calls

    async def pace(self) -> None:
        if self._last_call is not None:
            wait = self._interval - (self._clock() - self._last_call)
            if wait > 0:
                await self._sleep(wait)
        self._last_call = self._clock()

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
        for retry in range(2):
            if self._pace_calls:
                await self.pace()
            try:
                response = await self._http.post(
                    "/chat/completions", json=payload, timeout=timeout_seconds
                )
            except httpx.TimeoutException as exc:
                raise LLMFailure("timeout") from exc
            except httpx.HTTPError as exc:
                raise LLMFailure("server", type(exc).__name__) from exc
            if response.status_code != 429 or retry == 1:
                return response
            await self._sleep(_retry_after(response))
        return response

    def _read(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code in (401, 403):
            raise LLMFailure("auth", _message(response))
        if response.status_code == 429:
            raise LLMFailure("rate_limited", _message(response))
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
        items = response.json().get("data") or response.json().get("models") or []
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
        return max(1.0, min(MAX_RETRY_WAIT_SECONDS, float(response.headers.get("retry-after", 20))))
    except ValueError:
        return 20.0


def free_choice(env: dict[str, str] | None = None, **kwargs: Any) -> Choice | None:
    values = os.environ if env is None else env
    key = values.get("FREE_LLM_API_KEY", "").strip()
    if not key:
        return None
    provider = values.get("FREE_LLM_PROVIDER", "gemini").strip().lower()
    preset = PRESETS.get(provider)
    base_url = values.get("FREE_LLM_BASE_URL", "").strip() or (preset[0] if preset else "")
    model = values.get("FREE_LLM_MODEL", "").strip() or (preset[1] if preset else "")
    if not base_url or not model:
        raise SystemExit(
            "FREE_LLM_PROVIDER is not gemini, groq or openrouter: "
            "set FREE_LLM_BASE_URL and FREE_LLM_MODEL."
        )
    interval = float(values.get("FREE_LLM_MIN_INTERVAL_SECONDS", DEFAULT_INTERVAL_SECONDS))
    extra = {"reasoning_effort": "none"} if provider == "gemini" and "2.5-flash" in model else None
    client = OpenAICompatClient(
        api_key=key,
        base_url=base_url,
        min_interval_seconds=interval,
        extra_body=extra,
        pace_calls=False,
        **kwargs,
    )
    return Choice(client, provider, model, is_claude=False)


def pick_client(claude_key: str | None, claude_model: str) -> Choice | None:
    free = free_choice()
    if free is not None:
        return free
    claude = build_client(claude_key)
    return Choice(claude, "claude", claude_model, is_claude=True) if claude else None


async def _list_models() -> int:
    choice = free_choice()
    if choice is None or not isinstance(choice.client, OpenAICompatClient):
        print("Set FREE_LLM_API_KEY (and FREE_LLM_PROVIDER) first.")
        return 2
    try:
        for name in await choice.client.models():
            print(name)
    except LLMFailure as failure:
        print(f"Could not list models: {failure}")
        return 1
    finally:
        await choice.client.aclose()
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["models"]:
        raise SystemExit(asyncio.run(_list_models()))
    print("usage: python -m scripts.free_llm models")
    raise SystemExit(2)
