import json
from types import SimpleNamespace

import pytest

from app.genie.agent import MAX_TOOL_CALLS_PER_TURN, run_agent_loop
from app.genie.llm import LLMResponse, ToolCall


class FakeLLM:
    def __init__(self, responses: list[LLMResponse]):
        self._responses = list(responses)
        self.calls = []

    async def complete(self, messages, tools=None):
        self.calls.append((messages, tools))
        return self._responses.pop(0)


class FakeMCP:
    def __init__(self, tool_names: list[str], handler):
        self._tools = [
            SimpleNamespace(
                name=name,
                description=f"{name} tool",
                input_schema={"type": "object", "properties": {}},
            )
            for name in tool_names
        ]
        self._handler = handler
        self.called = []

    async def list_tools(self):
        return SimpleNamespace(tools=self._tools)

    async def call_tool(self, name: str, arguments: dict):
        self.called.append((name, arguments))
        return self._handler(name, arguments)


def _json_result(payload: dict, is_error: bool = False):
    return SimpleNamespace(
        is_error=is_error,
        structured_content=None if is_error else payload,
        content=[SimpleNamespace(text=json.dumps(payload))],
    )


async def _collect(gen):
    events = []
    async for event in gen:
        events.append(event)
    return events


@pytest.mark.anyio
async def test_agent_executes_tool_and_replies():
    llm = FakeLLM(
        [
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(id="c1", name="search_restaurants", arguments={"query": "dosa"})
                ],
            ),
            LLMResponse(text="I found Dosa Hub.", provider="groq", model="llama"),
        ]
    )
    mcp = FakeMCP(
        ["search_restaurants", "view_cart"],
        lambda name, args: _json_result({"restaurants": [{"name": "Dosa Hub"}]}),
    )

    events = await _collect(
        run_agent_loop(
            llm=llm,
            mcp_client=mcp,
            system_prompt="You are Genie.",
            history=[],
            user_text="Find dosa",
        )
    )

    assert mcp.called == [("search_restaurants", {"query": "dosa"})]
    assert [e.type for e in events] == ["tool_call", "tool_result", "message", "done"]
    assert events[2].data["text"] == "I found Dosa Hub."


@pytest.mark.anyio
async def test_agent_stops_at_max_tool_calls():
    looping = [
        LLMResponse(
            text="",
            tool_calls=[ToolCall(id=f"c{i}", name="view_cart", arguments={})],
        )
        for i in range(MAX_TOOL_CALLS_PER_TURN + 3)
    ]
    llm = FakeLLM(looping)
    mcp = FakeMCP(["view_cart"], lambda name, args: _json_result({"total": 0}))

    events = await _collect(
        run_agent_loop(
            llm=llm,
            mcp_client=mcp,
            system_prompt="sys",
            history=[],
            user_text="loop forever",
        )
    )

    assert len(mcp.called) == MAX_TOOL_CALLS_PER_TURN
    assert events[-2].type == "message"
    assert events[-2].data["limit_reached"] is True
    assert events[-1].data["tool_calls_used"] == MAX_TOOL_CALLS_PER_TURN


@pytest.mark.anyio
async def test_agent_emits_preview_event():
    llm = FakeLLM(
        [
            LLMResponse(
                text="",
                tool_calls=[ToolCall(id="c1", name="preview_order", arguments={})],
            ),
            LLMResponse(text="Here is your preview. Reply yes to place it."),
        ]
    )
    preview = {"confirmation_id": "cnf_abc", "cart": {"total": 250}, "warnings": []}
    mcp = FakeMCP(["preview_order"], lambda name, args: _json_result(preview))

    events = await _collect(
        run_agent_loop(
            llm=llm,
            mcp_client=mcp,
            system_prompt="sys",
            history=[],
            user_text="preview",
        )
    )

    types = [e.type for e in events]
    assert "preview" in types
    preview_event = next(e for e in events if e.type == "preview")
    assert preview_event.data["preview"]["confirmation_id"] == "cnf_abc"
