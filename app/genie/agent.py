"""Hand-written Genie agent loop that talks to /mcp over HTTP."""

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.genie.llm import ChatLLM, LLMError, LLMMessage, ToolCall, ToolSpec

MAX_TOOL_CALLS_PER_TURN = 8


@dataclass(frozen=True)
class AgentEvent:
    type: str
    data: dict[str, Any] = field(default_factory=dict)

    def as_sse(self) -> str:
        payload = json.dumps({"type": self.type, **self.data}, ensure_ascii=False)
        return f"event: {self.type}\ndata: {payload}\n\n"


def _tool_result_payload(result: Any) -> tuple[dict[str, Any] | str, bool]:
    """Extract JSON payload and error flag from an MCP CallToolResult."""
    is_error = bool(getattr(result, "is_error", False))
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict) and not is_error:
        return structured, False

    texts = [
        block.text
        for block in getattr(result, "content", []) or []
        if getattr(block, "text", None)
    ]
    raw = "\n".join(texts).strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed, is_error
        except json.JSONDecodeError:
            pass
    return raw or ("Tool failed" if is_error else "{}"), is_error


def _mcp_tool_to_spec(tool: Any) -> ToolSpec:
    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
    if not isinstance(schema, dict):
        schema = {"type": "object", "properties": {}}
    return ToolSpec(
        name=tool.name,
        description=tool.description or "",
        parameters=schema,
    )


def _format_for_llm(payload: dict[str, Any] | str, is_error: bool) -> str:
    if isinstance(payload, dict):
        body = {"is_error": True, **payload} if is_error else payload
        return json.dumps(body, ensure_ascii=False)
    return json.dumps({"is_error": is_error, "text": payload}, ensure_ascii=False)


# Hook signature: (tool_name, args, allowed_tools) -> (final_args, refusal_message | None)
ToolGuard = Callable[[str, dict[str, Any], set[str]], tuple[dict[str, Any], str | None]]
ToolFilter = Callable[[list[ToolSpec]], list[ToolSpec]]


async def run_agent_loop(
    *,
    llm: ChatLLM,
    mcp_client: Any,
    system_prompt: str,
    history: list[LLMMessage],
    user_text: str,
    max_tool_calls: int = MAX_TOOL_CALLS_PER_TURN,
    filter_tools: ToolFilter | None = None,
    guard_tool: ToolGuard | None = None,
) -> AsyncIterator[AgentEvent]:
    """Run one user turn against an already-connected MCP client, yielding events."""
    listed = await mcp_client.list_tools()
    raw_tools = getattr(listed, "tools", listed) or []
    all_specs = [_mcp_tool_to_spec(t) for t in raw_tools]
    active_specs = filter_tools(all_specs) if filter_tools else all_specs
    allowed_names = {t.name for t in active_specs}

    messages: list[LLMMessage] = [
        LLMMessage(role="system", content=system_prompt),
        *history,
        LLMMessage(role="user", content=user_text),
    ]

    tool_calls_used = 0
    prompt_tokens = 0
    completion_tokens = 0
    last_provider = ""
    last_model = ""
    while True:
        try:
            reply = await llm.complete(messages, tools=active_specs)
        except LLMError as exc:
            yield AgentEvent("error", {"message": f"LLM unavailable: {exc}"})
            yield AgentEvent(
                "done",
                {
                    "tool_calls_used": tool_calls_used,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "provider": last_provider,
                    "model": last_model,
                },
            )
            return

        prompt_tokens += int(getattr(reply, "prompt_tokens", 0) or 0)
        completion_tokens += int(getattr(reply, "completion_tokens", 0) or 0)
        if getattr(reply, "provider", ""):
            last_provider = reply.provider
        if getattr(reply, "model", ""):
            last_model = reply.model

        if not reply.tool_calls:
            text = reply.text.strip() or "Done."
            yield AgentEvent(
                "message",
                {"text": text, "provider": reply.provider, "model": reply.model},
            )
            yield AgentEvent(
                "done",
                {
                    "tool_calls_used": tool_calls_used,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "provider": last_provider,
                    "model": last_model,
                },
            )
            return

        messages.append(
            LLMMessage(role="assistant", content=reply.text, tool_calls=reply.tool_calls)
        )

        for call in reply.tool_calls:
            if tool_calls_used >= max_tool_calls:
                yield AgentEvent(
                    "message",
                    {
                        "text": (
                            f"I stopped after {max_tool_calls} tool calls to avoid a loop. "
                            "Please rephrase or break your request into smaller steps."
                        ),
                        "limit_reached": True,
                    },
                )
                yield AgentEvent(
                    "done",
                    {
                        "tool_calls_used": tool_calls_used,
                        "limit_reached": True,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "provider": last_provider,
                        "model": last_model,
                    },
                )
                return

            tool_calls_used += 1
            args = dict(call.arguments)
            refusal: str | None = None
            if guard_tool is not None:
                args, refusal = guard_tool(call.name, args, allowed_names)
            elif call.name not in allowed_names:
                refusal = f"Tool '{call.name}' is not available right now."

            if refusal is not None:
                blocked = {"code": "TOOL_BLOCKED", "message": refusal}
                yield AgentEvent(
                    "tool_result",
                    {"name": call.name, "arguments": args, "result": blocked, "is_error": True},
                )
                messages.append(
                    LLMMessage(
                        role="tool",
                        tool_call_id=call.id,
                        name=call.name,
                        content=_format_for_llm(blocked, True),
                    )
                )
                continue

            yield AgentEvent("tool_call", {"name": call.name, "arguments": args})
            result = await mcp_client.call_tool(call.name, args)
            payload, is_error = _tool_result_payload(result)
            yield AgentEvent(
                "tool_result",
                {"name": call.name, "arguments": args, "result": payload, "is_error": is_error},
            )

            if not is_error and isinstance(payload, dict):
                if call.name == "preview_order" and payload.get("confirmation_id"):
                    yield AgentEvent("preview", {"preview": payload})
                elif call.name == "place_order":
                    if payload.get("status") == "needs_reconfirmation":
                        yield AgentEvent("reconfirmation", {"placement": payload})
                    elif payload.get("status") == "placed":
                        yield AgentEvent("order_placed", {"placement": payload})

            messages.append(
                LLMMessage(
                    role="tool",
                    tool_call_id=call.id,
                    name=call.name,
                    content=_format_for_llm(payload, is_error),
                )
            )


async def run_turn_over_mcp(
    *,
    llm: ChatLLM,
    mcp_url: str,
    bearer_token: str,
    system_prompt: str,
    history: list[LLMMessage],
    user_text: str,
    transport: httpx2.AsyncBaseTransport | None = None,
    max_tool_calls: int = MAX_TOOL_CALLS_PER_TURN,
    filter_tools: ToolFilter | None = None,
    guard_tool: ToolGuard | None = None,
) -> AsyncIterator[AgentEvent]:
    """Open an authenticated MCP client to /mcp and stream events for one turn."""
    client_kwargs: dict[str, Any] = {"headers": {"Authorization": f"Bearer {bearer_token}"}}
    if transport is not None:
        client_kwargs["transport"] = transport
    async with (
        httpx2.AsyncClient(**client_kwargs) as http,
        Client(streamable_http_client(mcp_url, http_client=http)) as mcp,
    ):
        async for event in run_agent_loop(
            llm=llm,
            mcp_client=mcp,
            system_prompt=system_prompt,
            history=history,
            user_text=user_text,
            max_tool_calls=max_tool_calls,
            filter_tools=filter_tools,
            guard_tool=guard_tool,
        ):
            yield event
