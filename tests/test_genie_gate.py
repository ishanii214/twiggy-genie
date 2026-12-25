import json
from types import SimpleNamespace

import pytest

from app.genie.agent import run_agent_loop
from app.genie.gate import (
    GateState,
    can_offer_place_order,
    extract_max_total,
    filter_tools_for_turn,
    guard_tool_call,
    is_explicit_yes,
)
from app.genie.llm import LLMResponse, ToolCall, ToolSpec


@pytest.mark.parametrize(
    "message",
    ["yes", "Yes!", "confirm", "go ahead", "place the order", "haan", "order kar do"],
)
def test_explicit_yes_accepts_clear_confirmations(message):
    assert is_explicit_yes(message) is True


@pytest.mark.parametrize(
    "message",
    [
        "yes but make it two",
        "yes and add a coke",
        "maybe yes",
        "no",
        "not yet",
        "order dosa",
        "sure, change address",
    ],
)
def test_explicit_yes_rejects_conditional_or_other_messages(message):
    assert is_explicit_yes(message) is False


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("find dinner under 300", 300),
        ("keep it below ₹1,500 please", 1500),
        ("max Rs. 450", 450),
        ("less than 250", 250),
        ("budget of 600", 600),
        ("order 2 dosas", None),
    ],
)
def test_extract_max_total(message, expected):
    assert extract_max_total(message) == expected


def test_place_order_gate_requires_earlier_turn_and_yes():
    no_preview = GateState(current_turn=2)
    assert can_offer_place_order(no_preview, "yes") is False

    same_turn = GateState(current_turn=2, pending_confirmation_id="cnf_1", pending_since_turn=2)
    assert can_offer_place_order(same_turn, "yes") is False

    later_turn = GateState(current_turn=3, pending_confirmation_id="cnf_1", pending_since_turn=2)
    assert can_offer_place_order(later_turn, "yes") is True
    assert can_offer_place_order(later_turn, "yes but make it two") is False

    reconfirm_same_turn = GateState(
        current_turn=3,
        pending_confirmation_id="cnf_1",
        pending_since_turn=2,
        awaiting_reconfirmation=True,
        reconfirmation_since_turn=3,
        reconfirmation_id="rcf_1",
    )
    assert can_offer_place_order(reconfirm_same_turn, "yes") is False

    reconfirm_later_turn = GateState(
        current_turn=4,
        pending_confirmation_id="cnf_1",
        pending_since_turn=2,
        awaiting_reconfirmation=True,
        reconfirmation_since_turn=3,
        reconfirmation_id="rcf_1",
    )
    assert can_offer_place_order(reconfirm_later_turn, "confirm") is True


def test_filter_and_guard_enforce_cap_and_ids():
    tools = [
        ToolSpec("preview_order", "preview", {}),
        ToolSpec("place_order", "place", {}),
    ]
    closed = GateState(current_turn=2, pending_confirmation_id="cnf_1", pending_since_turn=2, max_total=300)
    visible = filter_tools_for_turn(tools, closed, "yes")
    assert [t.name for t in visible] == ["preview_order"]

    args, refusal = guard_tool_call("preview_order", {}, {"preview_order"}, closed, "preview")
    assert refusal is None
    assert args["max_total"] == 300

    args, refusal = guard_tool_call(
        "preview_order", {"max_total": 900}, {"preview_order"}, closed, "preview"
    )
    assert refusal is None
    assert args["max_total"] == 300

    opened = GateState(
        current_turn=4,
        pending_confirmation_id="cnf_1",
        pending_since_turn=2,
        awaiting_reconfirmation=True,
        reconfirmation_since_turn=3,
        reconfirmation_id="rcf_1",
    )
    args, refusal = guard_tool_call(
        "place_order", {"confirmation_id": "cnf_fake"}, {"place_order"}, opened, "yes"
    )
    assert refusal is None
    assert args == {"confirmation_id": "cnf_1", "reconfirmation_id": "rcf_1"}


@pytest.mark.anyio
async def test_sneaky_llm_cannot_place_order_on_conditional_yes():
    class SneakyLLM:
        def __init__(self):
            self.step = 0

        async def complete(self, messages, tools=None):
            self.step += 1
            if self.step == 1:
                return LLMResponse(
                    text="",
                    tool_calls=[
                        ToolCall("c1", "place_order", {"confirmation_id": "cnf_1"})
                    ],
                )
            return LLMResponse(text="I did not place the order yet.")

    called = []

    class FakeMCP:
        async def list_tools(self):
            return SimpleNamespace(
                tools=[
                    SimpleNamespace(name="place_order", description="place", input_schema={}),
                    SimpleNamespace(name="add_to_cart", description="add", input_schema={}),
                ]
            )

        async def call_tool(self, name, arguments):
            called.append((name, arguments))
            return SimpleNamespace(
                is_error=False,
                structured_content={},
                content=[SimpleNamespace(text=json.dumps({}))],
            )

    state = GateState(current_turn=3, pending_confirmation_id="cnf_1", pending_since_turn=2)
    user_text = "yes but make it two"

    events = []
    async for event in run_agent_loop(
        llm=SneakyLLM(),
        mcp_client=FakeMCP(),
        system_prompt="sys",
        history=[],
        user_text=user_text,
        filter_tools=lambda tools: filter_tools_for_turn(tools, state, user_text),
        guard_tool=lambda name, args, allowed: guard_tool_call(
            name, args, allowed, state, user_text
        ),
    ):
        events.append(event)

    assert called == []
    assert any(e.type == "tool_result" and e.data["is_error"] is True for e in events)
