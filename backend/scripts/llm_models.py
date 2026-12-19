from __future__ import annotations

import asyncio

from app.ai_dj.llm import LLMFailure, OpenAICompatClient
from app.config import get_settings


async def main() -> int:
    settings = get_settings()
    if settings.llm_api_key is None:
        print("Set LLM_API_KEY (and LLM_PROVIDER) first.")
        return 2
    client = OpenAICompatClient(
        api_key=settings.llm_api_key.get_secret_value(), base_url=settings.llm_endpoint
    )
    try:
        for name in await client.models():
            print(name)
    except LLMFailure as failure:
        print(f"Could not list models: {failure}")
        return 1
    finally:
        await client.aclose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
