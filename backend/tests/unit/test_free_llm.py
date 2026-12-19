from __future__ import annotations

import json

import httpx
import pytest

from app.ai_dj.llm import LLMFailure
from scripts.free_llm import PRESETS, OpenAICompatClient, free_choice

SCHEMA = {"type": "object", "properties": {"script": {"type": "string"}}, "required": ["script"]}


def reply(content: str, finish: str = "stop") -> dict:
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}]}


class Recorder:
    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)

    def body(self, index: int) -> dict:
        return json.loads(self.requests[index].content)


def make(recorder: Recorder, **kwargs) -> tuple[OpenAICompatClient, list[float]]:
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    client = OpenAICompatClient(
        api_key="test-key",
        base_url="https://llm.example.test/v1/",
        transport=httpx.MockTransport(recorder),
        sleep=sleep,
        clock=kwargs.pop("clock", lambda: 100.0),
        **kwargs,
    )
    return client, slept


async def ask(client: OpenAICompatClient) -> dict:
    return await client.structured(
        model="m", system="be brief", user="go", schema=SCHEMA, max_tokens=300, timeout_seconds=5
    )


async def test_returns_the_json_object_and_sends_the_schema_in_the_prompt() -> None:
    rec = Recorder(httpx.Response(200, json=reply('{"script": "Next: Glass Harbour."}')))
    client, _ = make(rec)
    assert await ask(client) == {"script": "Next: Glass Harbour."}
    request = rec.requests[0]
    assert str(request.url) == "https://llm.example.test/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key"
    body = rec.body(0)
    assert body["response_format"] == {"type": "json_object"}
    assert "be brief" in body["messages"][0]["content"]
    assert '"script"' in body["messages"][0]["content"]
    assert body["messages"][1] == {"role": "user", "content": "go"}
    assert body["max_tokens"] >= 1024


async def test_accepts_a_reply_wrapped_in_a_code_fence() -> None:
    rec = Recorder(httpx.Response(200, json=reply('```json\n{"script": "Hi."}\n```')))
    client, _ = make(rec)
    assert await ask(client) == {"script": "Hi."}


async def test_retries_once_without_the_optional_fields_when_the_provider_refuses_them() -> None:
    rec = Recorder(
        httpx.Response(400, json={"error": {"message": "response_format is not supported"}}),
        httpx.Response(200, json=reply('{"script": "ok"}')),
    )
    client, _ = make(rec, extra_body={"reasoning_effort": "none"})
    assert await ask(client) == {"script": "ok"}
    assert "response_format" in rec.body(0) and rec.body(0)["reasoning_effort"] == "none"
    assert "response_format" not in rec.body(1) and "reasoning_effort" not in rec.body(1)


async def test_a_second_400_is_reported_with_the_providers_message() -> None:
    rec = Recorder(
        httpx.Response(400, json={"error": {"message": "unknown model"}}),
        httpx.Response(400, json={"error": {"message": "unknown model"}}),
    )
    client, _ = make(rec)
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == "server"
    assert "unknown model" in str(caught.value)


@pytest.mark.parametrize("status", [401, 403])
async def test_a_bad_key_is_an_auth_failure(status: int) -> None:
    rec = Recorder(httpx.Response(status, json={"error": {"message": "bad key"}}))
    client, _ = make(rec)
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == "auth"


async def test_waits_for_retry_after_once_then_succeeds() -> None:
    rec = Recorder(
        httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "slow down"}}),
        httpx.Response(200, json=reply('{"script": "ok"}')),
    )
    client, slept = make(rec)
    assert await ask(client) == {"script": "ok"}
    assert 7.0 in slept
    assert len(rec.requests) == 2


async def test_gives_up_after_a_second_429() -> None:
    rec = Recorder(httpx.Response(429, json={}), httpx.Response(429, json={}))
    client, _ = make(rec)
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == "rate_limited"


async def test_caps_a_huge_retry_after() -> None:
    rec = Recorder(
        httpx.Response(429, headers={"retry-after": "9999"}, json={}),
        httpx.Response(200, json=reply('{"script": "ok"}')),
    )
    client, slept = make(rec)
    await ask(client)
    assert max(slept) <= 60.0


@pytest.mark.parametrize(
    ("content", "finish", "kind"),
    [
        ('{"script": "cut', "length", "truncated"),
        ("", "content_filter", "refusal"),
        ("not json at all", "stop", "invalid"),
        ('["a list"]', "stop", "invalid"),
    ],
)
async def test_bad_model_output_is_a_typed_failure(content: str, finish: str, kind: str) -> None:
    rec = Recorder(httpx.Response(200, json=reply(content, finish)))
    client, _ = make(rec)
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == kind


async def test_an_unexpected_body_is_invalid() -> None:
    rec = Recorder(httpx.Response(200, json={"nope": 1}))
    client, _ = make(rec)
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == "invalid"


async def test_a_timeout_is_a_timeout() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client = OpenAICompatClient(
        api_key="k", base_url="https://x.test", transport=httpx.MockTransport(boom)
    )
    with pytest.raises(LLMFailure) as caught:
        await ask(client)
    assert caught.value.kind == "timeout"


async def test_spaces_calls_apart_to_stay_under_a_free_rate_limit() -> None:
    now = [100.0]
    rec = Recorder(httpx.Response(200, json=reply("{}")), httpx.Response(200, json=reply("{}")))
    client, slept = make(rec, clock=lambda: now[0], min_interval_seconds=6.5)
    await ask(client)
    assert slept == []
    now[0] = 102.0
    await ask(client)
    assert slept == [pytest.approx(4.5)]


async def test_the_check_script_can_pace_outside_the_timed_call() -> None:
    now = [100.0]
    rec = Recorder(httpx.Response(200, json=reply("{}")), httpx.Response(200, json=reply("{}")))
    client, slept = make(rec, clock=lambda: now[0], min_interval_seconds=6.5, pace_calls=False)
    await client.pace()
    await ask(client)
    await ask(client)
    assert slept == []
    now[0] = 102.0
    await client.pace()
    assert slept == [pytest.approx(4.5)]


def test_the_default_gemini_model_is_not_the_one_closed_to_new_users() -> None:
    assert PRESETS["gemini"][1] == "gemini-3.5-flash-lite"


async def test_lists_models_for_the_person_choosing_one() -> None:
    rec = Recorder(httpx.Response(200, json={"data": [{"id": "b-model"}, {"id": "a-model"}]}))
    client, _ = make(rec)
    assert await client.models() == ["a-model", "b-model"]


def test_nothing_is_chosen_without_a_key() -> None:
    assert free_choice({}) is None
    assert free_choice({"FREE_LLM_API_KEY": "  "}) is None


def test_a_preset_supplies_the_address_and_model() -> None:
    choice = free_choice({"FREE_LLM_API_KEY": "k", "FREE_LLM_PROVIDER": "groq"})
    assert choice is not None
    assert (choice.provider, choice.model, choice.is_claude) == ("groq", PRESETS["groq"][1], False)


def test_explicit_settings_override_the_preset() -> None:
    choice = free_choice(
        {"FREE_LLM_API_KEY": "k", "FREE_LLM_PROVIDER": "groq", "FREE_LLM_MODEL": "my-model"}
    )
    assert choice is not None and choice.model == "my-model"


def test_an_unknown_provider_without_an_address_is_refused() -> None:
    with pytest.raises(SystemExit):
        free_choice({"FREE_LLM_API_KEY": "k", "FREE_LLM_PROVIDER": "mystery"})


def test_a_custom_provider_works_with_an_address_and_model() -> None:
    choice = free_choice(
        {
            "FREE_LLM_API_KEY": "k",
            "FREE_LLM_PROVIDER": "mystery",
            "FREE_LLM_BASE_URL": "https://x.test/v1",
            "FREE_LLM_MODEL": "m",
        }
    )
    assert choice is not None and choice.provider == "mystery"


def test_the_key_never_appears_in_the_choice_text() -> None:
    choice = free_choice({"FREE_LLM_API_KEY": "super-secret-value", "FREE_LLM_PROVIDER": "gemini"})
    assert choice is not None
    assert "super-secret-value" not in repr(choice) + choice.provider + choice.model
