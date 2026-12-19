from __future__ import annotations

import json

import httpx
import pytest
from pydantic import ValidationError

from app.ai_dj.llm import LLMFailure, OpenAICompatClient, build_client
from app.config import LLM_PRESETS
from tests.conftest import make_settings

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


def make(recorder: Recorder, clock=lambda: 100.0, **kwargs) -> OpenAICompatClient:
    return OpenAICompatClient(
        api_key="test-key",
        base_url="https://llm.example.test/v1/",
        transport=httpx.MockTransport(recorder),
        clock=clock,
        **kwargs,
    )


async def ask(client: OpenAICompatClient) -> dict:
    return await client.structured(
        model="m", system="be brief", user="go", schema=SCHEMA, max_tokens=300, timeout_seconds=5
    )


class TestRequestShape:
    async def test_returns_the_json_object_and_sends_the_schema_in_the_prompt(self):
        rec = Recorder(httpx.Response(200, json=reply('{"script": "Next: Glass Harbour."}')))
        assert await ask(make(rec)) == {"script": "Next: Glass Harbour."}
        request = rec.requests[0]
        assert str(request.url) == "https://llm.example.test/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        body = rec.body(0)
        assert body["response_format"] == {"type": "json_object"}
        assert "be brief" in body["messages"][0]["content"]
        assert '"script"' in body["messages"][0]["content"]
        assert body["messages"][1] == {"role": "user", "content": "go"}
        assert body["max_tokens"] >= 1024

    async def test_sampling_and_tool_parameters_are_never_sent(self):
        rec = Recorder(httpx.Response(200, json=reply("{}")))
        await ask(make(rec))
        for forbidden in ("temperature", "top_p", "top_k", "tool_choice", "tools"):
            assert forbidden not in rec.body(0)

    async def test_accepts_a_reply_wrapped_in_a_code_fence(self):
        rec = Recorder(httpx.Response(200, json=reply('```json\n{"script": "Hi."}\n```')))
        assert await ask(make(rec)) == {"script": "Hi."}

    async def test_retries_once_without_the_optional_fields_when_the_provider_refuses_them(self):
        rec = Recorder(
            httpx.Response(400, json={"error": {"message": "response_format is not supported"}}),
            httpx.Response(200, json=reply('{"script": "ok"}')),
        )
        client = make(rec, extra_body={"reasoning_effort": "none"})
        assert await ask(client) == {"script": "ok"}
        assert "response_format" in rec.body(0) and rec.body(0)["reasoning_effort"] == "none"
        assert "response_format" not in rec.body(1) and "reasoning_effort" not in rec.body(1)

    async def test_lists_models_for_the_person_choosing_one(self):
        rec = Recorder(httpx.Response(200, json={"data": [{"id": "b-model"}, {"id": "a-model"}]}))
        assert await make(rec).models() == ["a-model", "b-model"]


class TestFailures:
    async def test_a_second_400_is_reported_with_the_providers_message(self):
        rec = Recorder(
            httpx.Response(400, json={"error": {"message": "unknown model"}}),
            httpx.Response(400, json={"error": {"message": "unknown model"}}),
        )
        with pytest.raises(LLMFailure) as caught:
            await ask(make(rec))
        assert caught.value.kind == "server"
        assert "unknown model" in str(caught.value)

    @pytest.mark.parametrize("status", [401, 403])
    async def test_a_bad_key_is_an_auth_failure(self, status):
        rec = Recorder(httpx.Response(status, json={"error": {"message": "bad key"}}))
        with pytest.raises(LLMFailure) as caught:
            await ask(make(rec))
        assert caught.value.kind == "auth"

    async def test_a_server_error_is_a_server_failure(self):
        rec = Recorder(httpx.Response(503, json={"error": {"message": "overloaded"}}))
        with pytest.raises(LLMFailure) as caught:
            await ask(make(rec))
        assert caught.value.kind == "server"

    @pytest.mark.parametrize(
        ("content", "finish", "kind"),
        [
            ('{"script": "cut', "length", "truncated"),
            ("", "content_filter", "refusal"),
            ("not json at all", "stop", "invalid"),
            ('["a list"]', "stop", "invalid"),
            ('"a string"', "stop", "invalid"),
        ],
    )
    async def test_bad_model_output_is_a_typed_failure(self, content, finish, kind):
        rec = Recorder(httpx.Response(200, json=reply(content, finish)))
        with pytest.raises(LLMFailure) as caught:
            await ask(make(rec))
        assert caught.value.kind == kind

    async def test_an_unexpected_body_is_invalid(self):
        rec = Recorder(httpx.Response(200, json={"nope": 1}))
        with pytest.raises(LLMFailure) as caught:
            await ask(make(rec))
        assert caught.value.kind == "invalid"

    async def test_a_timeout_is_a_timeout(self):
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        client = OpenAICompatClient(
            api_key="k", base_url="https://x.test", transport=httpx.MockTransport(boom)
        )
        with pytest.raises(LLMFailure) as caught:
            await ask(client)
        assert caught.value.kind == "timeout"

    async def test_a_connection_error_is_a_server_failure(self):
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=request)

        client = OpenAICompatClient(
            api_key="k", base_url="https://x.test", transport=httpx.MockTransport(boom)
        )
        with pytest.raises(LLMFailure) as caught:
            await ask(client)
        assert caught.value.kind == "server"


class TestRateLimit:
    async def test_a_429_backs_off_for_retry_after_without_calling_again(self):
        now = [100.0]
        rec = Recorder(
            httpx.Response(429, headers={"retry-after": "20"}, json={}),
            httpx.Response(200, json=reply('{"script": "ok"}')),
        )
        client = make(rec, clock=lambda: now[0])
        with pytest.raises(LLMFailure) as first:
            await ask(client)
        assert first.value.kind == "rate_limited"

        now[0] = 110.0
        with pytest.raises(LLMFailure) as second:
            await ask(client)
        assert second.value.kind == "rate_limited_backoff"
        assert len(rec.requests) == 1

        now[0] = 121.0
        assert await ask(client) == {"script": "ok"}
        assert len(rec.requests) == 2

    async def test_a_429_never_sleeps_inside_the_call(self):
        rec = Recorder(httpx.Response(429, headers={"retry-after": "30"}, json={}))
        with pytest.raises(LLMFailure):
            await ask(make(rec))
        assert len(rec.requests) == 1

    async def test_a_huge_retry_after_is_capped(self):
        now = [0.0]
        rec = Recorder(
            httpx.Response(429, headers={"retry-after": "99999"}, json={}),
            httpx.Response(200, json=reply('{"script": "ok"}')),
        )
        client = make(rec, clock=lambda: now[0])
        with pytest.raises(LLMFailure):
            await ask(client)
        now[0] = 301.0
        assert await ask(client) == {"script": "ok"}

    async def test_a_missing_or_bad_retry_after_uses_a_default(self):
        now = [0.0]
        rec = Recorder(
            httpx.Response(429, headers={"retry-after": "soon"}, json={}),
            httpx.Response(200, json=reply('{"script": "ok"}')),
        )
        client = make(rec, clock=lambda: now[0])
        with pytest.raises(LLMFailure):
            await ask(client)
        now[0] = 31.0
        assert await ask(client) == {"script": "ok"}


class TestChoosingAProvider:
    def test_no_key_means_no_client(self):
        assert build_client(None, "https://x.test", "m") is None
        assert build_client("", "https://x.test", "m") is None

    def test_a_key_builds_a_client(self):
        assert isinstance(build_client("k", "https://x.test", "m"), OpenAICompatClient)

    def test_the_default_provider_is_gemini_with_a_model_open_to_new_users(self):
        settings = make_settings()
        assert settings.llm_provider == "gemini"
        assert settings.llm_model_name == LLM_PRESETS["gemini"][1] == "gemini-3.5-flash-lite"
        assert settings.llm_endpoint == LLM_PRESETS["gemini"][0]

    def test_a_preset_supplies_the_address_and_model(self):
        settings = make_settings(llm_provider="groq")
        assert settings.llm_endpoint == LLM_PRESETS["groq"][0]
        assert settings.llm_model_name == LLM_PRESETS["groq"][1]

    def test_explicit_settings_override_the_preset(self):
        settings = make_settings(
            llm_provider="groq", llm_model="my-model", llm_base_url="https://x.test"
        )
        assert (settings.llm_model_name, settings.llm_endpoint) == ("my-model", "https://x.test")

    def test_the_provider_name_is_case_insensitive(self):
        assert make_settings(llm_provider=" Gemini ").llm_provider == "gemini"

    def test_an_unknown_provider_without_an_address_is_refused(self):
        with pytest.raises(ValidationError, match="LLM_BASE_URL"):
            make_settings(llm_provider="mystery")

    def test_a_custom_provider_works_with_an_address_and_model(self):
        settings = make_settings(
            llm_provider="mystery", llm_base_url="https://x.test/v1", llm_model="m"
        )
        assert settings.llm_endpoint == "https://x.test/v1" and settings.llm_model_name == "m"
