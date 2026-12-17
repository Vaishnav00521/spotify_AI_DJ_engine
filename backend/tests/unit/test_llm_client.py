import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.ai_dj.llm import ClaudeClient, LLMFailure, build_client, request_options

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}


def message(text='{"a": "x"}', stop="end_turn", blocks=None):
    content = blocks if blocks is not None else [SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(stop_reason=stop, content=content)


class FakeMessages:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def client_with(outcome, clock=lambda: 0.0):
    messages = FakeMessages(outcome)
    return ClaudeClient("k", client=SimpleNamespace(messages=messages), clock=clock), messages


async def call(client, model="claude-haiku-5-5"):
    return await client.structured(
        model=model, system="s", user="u", schema=SCHEMA, max_tokens=400, timeout_seconds=2.5
    )


class TestRequestShape:
    async def test_haiku_request(self):
        client, messages = client_with(message())
        assert await call(client) == {"a": "x"}
        sent = messages.calls[0]
        assert sent["model"] == "claude-haiku-5-5"
        assert sent["max_tokens"] == 400 and sent["timeout"] == 2.5
        assert sent["thinking"] == {"type": "disabled"}
        assert sent["output_config"] == {
            "effort": "low",
            "format": {"type": "json_schema", "schema": SCHEMA},
        }
        assert sent["messages"] == [{"role": "user", "content": "u"}]

    async def test_sonnet_never_sends_disabled_thinking_and_gets_a_bigger_cap(self):
        client, messages = client_with(message())
        await call(client, "claude-sonnet-5-5")
        sent = messages.calls[0]
        assert "thinking" not in sent
        assert sent["max_tokens"] == 1024

    @pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"])
    async def test_forbidden_parameters_are_never_sent(self, model):
        client, messages = client_with(message())
        await call(client, model)
        sent = messages.calls[0]
        for forbidden in ("temperature", "top_p", "top_k", "tool_choice", "tools"):
            assert forbidden not in sent

    def test_request_options_are_per_model(self):
        assert request_options("claude-haiku-5-5", 400)["thinking"] == {"type": "disabled"}
        assert "thinking" not in request_options("claude-sonnet-5-5", 400)

    def test_the_real_client_is_built_without_retries(self):
        client = build_client("sk-test-placeholder")
        assert client is not None
        assert client._client.max_retries == 0

    def test_no_key_means_no_client(self):
        assert build_client(None) is None and build_client("") is None


class TestResponses:
    async def test_the_text_block_is_selected_by_type_not_position(self):
        blocks = [
            SimpleNamespace(type="thinking", thinking="hmm"),
            SimpleNamespace(type="text", text=json.dumps({"a": "picked"})),
        ]
        client, _ = client_with(message(blocks=blocks))
        assert await call(client) == {"a": "picked"}

    @pytest.mark.parametrize(
        ("stop", "kind"), [("refusal", "refusal"), ("max_tokens", "truncated")]
    )
    async def test_stop_reason_is_checked_before_content(self, stop, kind):
        client, _ = client_with(message(stop=stop))
        with pytest.raises(LLMFailure) as err:
            await call(client)
        assert err.value.kind == kind

    @pytest.mark.parametrize("text", ["not json", "[1, 2]", '"str"', ""])
    async def test_unusable_text_is_invalid(self, text):
        client, _ = client_with(message(text))
        with pytest.raises(LLMFailure) as err:
            await call(client)
        assert err.value.kind == "invalid"

    async def test_no_text_block_is_invalid(self):
        client, _ = client_with(message(blocks=[SimpleNamespace(type="thinking", thinking="x")]))
        with pytest.raises(LLMFailure) as err:
            await call(client)
        assert err.value.kind == "invalid"


def _request():
    return httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _status_error(cls, status, headers=None):
    response = httpx.Response(status, request=_request(), headers=headers or {})
    return cls("x", response=response, body=None)


class TestErrors:
    @pytest.mark.parametrize(
        ("error", "kind"),
        [
            (anthropic.APITimeoutError(request=_request()), "timeout"),
            (anthropic.APIConnectionError(request=_request()), "server"),
            (_status_error(anthropic.AuthenticationError, 401), "auth"),
            (_status_error(anthropic.InternalServerError, 500), "server"),
            (_status_error(anthropic.BadRequestError, 400), "server"),
        ],
    )
    async def test_each_sdk_error_maps_to_a_failure_kind(self, error, kind):
        client, _ = client_with(error)
        with pytest.raises(LLMFailure) as err:
            await call(client)
        assert err.value.kind == kind

    async def test_a_429_backs_off_for_retry_after_without_calling_again(self):
        now = [100.0]
        error = _status_error(anthropic.RateLimitError, 429, {"retry-after": "20"})
        client, messages = client_with(error, clock=lambda: now[0])
        with pytest.raises(LLMFailure) as first:
            await call(client)
        assert first.value.kind == "rate_limited"

        now[0] = 110.0
        with pytest.raises(LLMFailure) as second:
            await call(client)
        assert second.value.kind == "rate_limited_backoff"
        assert len(messages.calls) == 1

        now[0] = 121.0
        messages.outcome = message()
        assert await call(client) == {"a": "x"}
        assert len(messages.calls) == 2


class TestBilling:
    def _billing_error(self):
        response = httpx.Response(400, request=_request())
        body = {
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "message": "Your credit balance is too low to access the Anthropic API.",
            },
        }
        return anthropic.BadRequestError("x", response=response, body=body)

    async def test_an_empty_account_is_its_own_failure_and_stops_further_calls_for_a_while(self):
        now = [0.0]
        client, messages = client_with(self._billing_error(), clock=lambda: now[0])
        with pytest.raises(LLMFailure) as first:
            await call(client)
        assert first.value.kind == "billing"
        with pytest.raises(LLMFailure):
            await call(client)
        assert len(messages.calls) == 1
        now[0] = 301.0
        messages.outcome = message()
        assert await call(client) == {"a": "x"}

    async def test_other_400s_are_still_just_server_failures_with_no_back_off(self):
        client, messages = client_with(_status_error(anthropic.BadRequestError, 400))
        for _ in range(2):
            with pytest.raises(LLMFailure) as err:
                await call(client)
            assert err.value.kind == "server"
        assert len(messages.calls) == 2
