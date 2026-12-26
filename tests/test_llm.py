import json

import httpx2
import pytest

from app.config import Settings
from app.genie.llm import (
    PROVIDER_URLS,
    LLMMessage,
    LLMUnavailableError,
    ProviderAdapter,
    ProviderConfig,
    ToolCall,
    ToolSpec,
    build_adapter,
)


async def _no_sleep(_: float) -> None:
    pass


def _make_provider(name="groq", model="llama-3.3-70b-versatile", key="test-key"):
    return ProviderConfig(name=name, model=model, api_key=key)


@pytest.mark.anyio
async def test_sends_openai_payload_and_parses_tool_calls():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "usage": {"prompt_tokens": 120, "completion_tokens": 35},
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "search_restaurants",
                                        "arguments": '{"query": "dosa"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter([_make_provider("gemini", "gemini-2.5-flash")], http_client=client)
        reply = await adapter.complete(
            [
                LLMMessage(role="system", content="You are Genie."),
                LLMMessage(role="user", content="Find dosa"),
                LLMMessage(
                    role="assistant",
                    tool_calls=[ToolCall(id="c0", name="view_cart", arguments={})],
                ),
                LLMMessage(role="tool", tool_call_id="c0", content='{"total": 0}'),
            ],
            tools=[
                ToolSpec(
                    name="search_restaurants",
                    description="Search open restaurants",
                    parameters={"type": "object", "properties": {"query": {"type": "string"}}},
                )
            ],
        )

    assert seen["url"] == PROVIDER_URLS["gemini"]
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["model"] == "gemini-2.5-flash"
    assert seen["body"]["tools"][0]["function"]["name"] == "search_restaurants"
    assert reply.provider == "gemini"
    assert reply.prompt_tokens == 120
    assert reply.completion_tokens == 35
    assert reply.tool_calls == [
        ToolCall(id="call_1", name="search_restaurants", arguments={"query": "dosa"})
    ]


@pytest.mark.anyio
async def test_retries_on_429_then_succeeds():
    attempts = 0
    delays = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            return httpx2.Response(429, headers={"Retry-After": "1"})
        return httpx2.Response(200, json={"choices": [{"message": {"content": "Hello!"}}]})

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter(
            [_make_provider("groq", "llama")], http_client=client, sleep=fake_sleep
        )
        reply = await adapter.complete([LLMMessage(role="user", content="hi")])

    assert attempts == 2
    assert delays == [1.0]
    assert reply.text == "Hello!"


@pytest.mark.anyio
async def test_falls_back_to_second_provider():
    called = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        called.append(str(request.url))
        if "groq" in str(request.url):
            return httpx2.Response(503)
        return httpx2.Response(
            200, json={"choices": [{"message": {"content": "From OpenRouter"}}]}
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter(
            [
                _make_provider("groq", "m1", "k1"),
                _make_provider("openrouter", "m2", "k2"),
            ],
            http_client=client,
            max_retries=1,
            sleep=_no_sleep,
        )
        reply = await adapter.complete([LLMMessage(role="user", content="hi")])

    assert called == [PROVIDER_URLS["groq"], PROVIDER_URLS["groq"], PROVIDER_URLS["openrouter"]]
    assert reply.provider == "openrouter"
    assert reply.text == "From OpenRouter"


@pytest.mark.anyio
async def test_all_providers_failing_raises_unavailable():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(500)

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter(
            [_make_provider("groq", "m1"), _make_provider("gemini", "m2")],
            http_client=client,
            max_retries=0,
            sleep=_no_sleep,
        )
        with pytest.raises(LLMUnavailableError, match="groq.*gemini"):
            await adapter.complete([LLMMessage(role="user", content="hi")])


@pytest.mark.anyio
async def test_malformed_tool_arguments_become_empty_dict():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"id": "1", "function": {"name": "view_cart", "arguments": "{bad"}}
                            ]
                        }
                    }
                ]
            },
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter([_make_provider()], http_client=client)
        reply = await adapter.complete([LLMMessage(role="user", content="cart")])

    assert reply.tool_calls == [ToolCall(id="1", name="view_cart", arguments={})]


@pytest.mark.anyio
async def test_preserves_tool_call_extra_content():
    sig = {"google": {"thought_signature": "sig-123"}}
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["body"] = json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "call_sig",
                                    "type": "function",
                                    "extra_content": sig,
                                    "function": {"name": "view_cart", "arguments": "{}"},
                                }
                            ],
                        }
                    }
                ]
            },
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        adapter = ProviderAdapter([_make_provider("gemini", "gemini-2.5-flash")], http_client=client)
        first = await adapter.complete([LLMMessage(role="user", content="cart")])
        assert first.tool_calls[0].extra_content == sig

        await adapter.complete(
            [
                LLMMessage(role="user", content="cart"),
                LLMMessage(role="assistant", tool_calls=first.tool_calls),
                LLMMessage(role="tool", tool_call_id="call_sig", content="{}"),
            ]
        )

    replayed = seen["body"]["messages"][1]["tool_calls"][0]
    assert replayed["extra_content"] == sig


def test_build_adapter_respects_settings():
    empty = Settings(_env_file=None)
    assert build_adapter(empty) is None

    configured = Settings(
        _env_file=None,
        gemini_api_key="g-key",
        openrouter_api_key="o-key",
        llm_primary_provider="gemini",
        llm_primary_model="gemini-2.5-flash",
        llm_fallback_provider="openrouter",
        llm_fallback_model="meta-llama/llama-3.3-70b-instruct",
        llm_primary_rpm=15,
    )
    adapter = build_adapter(configured)
    assert adapter is not None
    assert [(p.name, p.model, p.rpm) for p in adapter.providers] == [
        ("gemini", "gemini-2.5-flash", 15),
        ("openrouter", "meta-llama/llama-3.3-70b-instruct", None),
    ]
