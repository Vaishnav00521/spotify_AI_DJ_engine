from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any, Protocol

from anthropic import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
    AuthenticationError,
    RateLimitError,
)

from app.observability.logging import get_logger

log = get_logger("llm")


BILLING_BACKOFF_SECONDS = 300.0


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


def request_options(model: str, max_tokens: int) -> dict[str, Any]:
    options: dict[str, Any] = {
        "max_tokens": max_tokens,
        "output_config": {"effort": "low"},
    }
    if "haiku" in model:
        options["thinking"] = {"type": "disabled"}
    elif "sonnet" in model or "opus" in model or "fable" in model:
        options["max_tokens"] = max(max_tokens, 1024)
    return options


class ClaudeClient:
    def __init__(
        self,
        api_key: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        client: Any | None = None,
    ) -> None:
        self._client = client or AsyncAnthropic(api_key=api_key, max_retries=0, timeout=10.0)
        self._clock = clock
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
        options = request_options(model, max_tokens)
        options["output_config"] = {
            **options["output_config"],
            "format": {"type": "json_schema", "schema": schema},
        }
        try:
            response = await self._client.messages.create(
                model=model,
                system=system,
                messages=[{"role": "user", "content": user}],
                timeout=timeout_seconds,
                **options,
            )
        except APITimeoutError as exc:
            raise LLMFailure("timeout") from exc
        except AuthenticationError as exc:
            raise LLMFailure("auth") from exc
        except RateLimitError as exc:
            retry_after = _retry_after(exc)
            self._blocked_until = self._clock() + retry_after
            raise LLMFailure("rate_limited", f"retry in {retry_after:.0f}s") from exc
        except APIStatusError as exc:
            if _is_billing(exc):
                self._blocked_until = self._clock() + BILLING_BACKOFF_SECONDS
                raise LLMFailure("billing", "the account has no credit") from exc
            raise LLMFailure("server", type(exc).__name__) from exc
        except APIConnectionError as exc:
            raise LLMFailure("server", type(exc).__name__) from exc

        if response.stop_reason == "refusal":
            raise LLMFailure("refusal")
        if response.stop_reason == "max_tokens":
            raise LLMFailure("truncated")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise LLMFailure("invalid", "no text block")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMFailure("invalid", "not JSON") from exc
        if not isinstance(data, dict):
            raise LLMFailure("invalid", "not an object")
        return data


def _is_billing(error: APIStatusError) -> bool:
    body = error.body if isinstance(error.body, dict) else {}
    detail = body.get("error", {}) if isinstance(body.get("error"), dict) else {}
    return error.status_code == 400 and "credit balance" in str(detail.get("message", "")).lower()


def _retry_after(error: RateLimitError) -> float:
    try:
        return max(1.0, min(300.0, float(error.response.headers.get("retry-after", 30))))
    except (AttributeError, ValueError):
        return 30.0


def build_client(api_key: str | None) -> LLMClient | None:
    return ClaudeClient(api_key) if api_key else None
