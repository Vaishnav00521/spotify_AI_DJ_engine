from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from app.ai_dj.llm import LLMFailure


class FakeLLM:
    def __init__(
        self,
        answer: dict[str, Any] | Callable[..., dict[str, Any]] | Exception | None = None,
        *,
        delay: float = 0.0,
    ) -> None:
        self.answer = answer
        self.delay = delay
        self.calls: list[dict[str, Any]] = []

    async def structured(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.delay:
            await asyncio.sleep(self.delay)
        answer = self.answer
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            return answer(**kwargs)
        if answer is None:
            raise LLMFailure("invalid", "FakeLLM has no answer")
        return answer


def grounded(script: str, *ids: str) -> dict[str, Any]:
    return {"transitionScript": script, "sourceEvents": list(ids)}
