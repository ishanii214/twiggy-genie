"""Minimal LLM adapter with retry and fallback across Gemini, Groq, and OpenRouter.

All three providers expose an OpenAI-compatible chat completions endpoint, so one
small HTTP client handles them all without provider-specific SDK bloat.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx2

from app.config import LLMProvider, Settings

PROVIDER_URLS: dict[LLMProvider, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}

RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """Base error raised by the LLM adapter."""


class LLMUnavailableError(LLMError):
    """Raised when every configured provider failed."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]

    def as_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    # Provider metadata (e.g. Gemini's extra_content.google.thought_signature)
    # must be echoed back on the next turn so tool calling succeeds.
    extra_content: dict[str, Any] | None = None


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None

    def as_openai_message(self) -> dict[str, Any]:
        if self.role == "tool":
            return {
                "role": "tool",
                "tool_call_id": self.tool_call_id,
                "content": self.content,
            }
        message: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.role == "assistant" and self.tool_calls:
            message["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    },
                    **({"extra_content": call.extra_content} if call.extra_content else {}),
                }
                for call in self.tool_calls
            ]
        return message


@dataclass(frozen=True)
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass(frozen=True)
class ProviderConfig:
    name: LLMProvider
    model: str
    api_key: str
    rpm: int | None = None
    rpd: int | None = None
    tpm: int | None = None

    @property
    def url(self) -> str:
        return PROVIDER_URLS[self.name]


class ChatLLM(Protocol):
    async def complete(
        self, messages: list[LLMMessage], tools: list[ToolSpec] | None = None
    ) -> LLMResponse: ...


def _parse_arguments(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def parse_response(data: dict[str, Any], provider: str, model: str) -> LLMResponse:
    choices = data.get("choices") or []
    if not choices:
        raise LLMError(f"{provider} returned no choices")
    message = choices[0].get("message") or {}
    text = message.get("content") or ""
    tool_calls: list[ToolCall] = []
    for raw in message.get("tool_calls") or []:
        fn = raw.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        extra = raw.get("extra_content")
        tool_calls.append(
            ToolCall(
                id=raw.get("id") or f"call_{len(tool_calls)}",
                name=name,
                arguments=_parse_arguments(fn.get("arguments")),
                extra_content=extra if isinstance(extra, dict) else None,
            )
        )
    usage = data.get("usage") or {}
    return LLMResponse(
        text=text,
        tool_calls=tool_calls,
        provider=provider,
        model=model,
        prompt_tokens=int(usage.get("prompt_tokens") or 0),
        completion_tokens=int(usage.get("completion_tokens") or 0),
    )


class ProviderAdapter:
    """Calls the primary provider with retries, falling back to the secondary on failure."""

    def __init__(
        self,
        providers: list[ProviderConfig],
        *,
        http_client: httpx2.AsyncClient | None = None,
        max_retries: int = 2,
        base_delay: float = 0.5,
        timeout: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        if not providers:
            raise ValueError("At least one LLM provider is required")
        self.providers = providers
        self._client = http_client
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.timeout = timeout
        self._sleep = sleep

    async def complete(
        self, messages: list[LLMMessage], tools: list[ToolSpec] | None = None
    ) -> LLMResponse:
        errors: list[str] = []
        for provider in self.providers:
            try:
                return await self._call_with_retry(provider, messages, tools)
            except LLMError as exc:
                errors.append(f"{provider.name}/{provider.model}: {exc}")
        raise LLMUnavailableError("; ".join(errors))

    async def _call_with_retry(
        self,
        provider: ProviderConfig,
        messages: list[LLMMessage],
        tools: list[ToolSpec] | None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": provider.model,
            "messages": [m.as_openai_message() for m in messages],
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = [t.as_openai_tool() for t in tools]
            payload["tool_choice"] = "auto"

        headers = {"Authorization": f"Bearer {provider.api_key}"}

        for attempt in range(self.max_retries + 1):
            try:
                response = await self._post(provider.url, headers, payload)
            except (httpx2.TimeoutException, httpx2.ConnectError) as exc:
                if attempt == self.max_retries:
                    raise LLMError(f"network error: {exc}") from exc
                await self._sleep(self.base_delay * (2**attempt))
                continue

            if response.status_code in RETRYABLE_STATUSES:
                if attempt == self.max_retries:
                    raise LLMError(f"HTTP {response.status_code}")
                await self._sleep(self._retry_delay(response, attempt))
                continue

            if response.status_code >= 400:
                raise LLMError(f"HTTP {response.status_code}")

            try:
                data = response.json()
            except ValueError as exc:
                raise LLMError("invalid JSON response") from exc
            return parse_response(data, provider.name, provider.model)

        raise LLMError("exhausted retries")

    def _retry_delay(self, response: httpx2.Response, attempt: int) -> float:
        retry_after = response.headers.get("retry-after")
        if retry_after:
            try:
                return min(float(retry_after), 10.0)
            except ValueError:
                pass
        return self.base_delay * (2**attempt)

    async def _post(
        self, url: str, headers: dict[str, str], payload: dict[str, Any]
    ) -> httpx2.Response:
        if self._client is not None:
            return await self._client.post(url, headers=headers, json=payload, timeout=self.timeout)
        async with httpx2.AsyncClient(timeout=self.timeout) as client:
            return await client.post(url, headers=headers, json=payload)


def build_adapter(settings: Settings) -> ProviderAdapter | None:
    """Build an adapter from Settings, or return None if no LLM is configured."""
    providers: list[ProviderConfig] = []
    specs = [
        (
            settings.llm_primary_provider,
            settings.llm_primary_model,
            settings.llm_primary_rpm,
            settings.llm_primary_rpd,
            settings.llm_primary_tpm,
        ),
        (
            settings.llm_fallback_provider,
            settings.llm_fallback_model,
            settings.llm_fallback_rpm,
            settings.llm_fallback_rpd,
            settings.llm_fallback_tpm,
        ),
    ]
    for name, model, rpm, rpd, tpm in specs:
        if not name or not model:
            continue
        api_key = settings.api_key_for(name)
        if not api_key:
            continue
        providers.append(
            ProviderConfig(name=name, model=model, api_key=api_key, rpm=rpm, rpd=rpd, tpm=tpm)
        )
    return ProviderAdapter(providers) if providers else None
