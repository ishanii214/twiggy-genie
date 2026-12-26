"""Code-level ordering gate for Twiggy Genie.

The LLM cannot place an order on its own. `place_order` is only exposed and allowed
when a preview (or reconfirmation prompt) came from an earlier turn AND the user's
entire message is an explicit yes.
"""

import re
from dataclasses import dataclass
from typing import Any

from app.genie.llm import ToolSpec

# Whole-message phrases that count as an unambiguous confirmation.
EXPLICIT_YES_PHRASES = frozenset(
    {
        "y",
        "yes",
        "yes please",
        "yes go ahead",
        "yes confirm",
        "yes place it",
        "yes place the order",
        "yes order it",
        "yeah",
        "yep",
        "yup",
        "sure",
        "ok",
        "okay",
        "ok confirm",
        "ok go ahead",
        "confirm",
        "confirmed",
        "confirm order",
        "confirm it",
        "go ahead",
        "proceed",
        "order it",
        "place it",
        "place order",
        "place the order",
        "do it",
        "haan",
        "ha",
        "haa",
        "han",
        "haan ji",
        "bilkul",
        "pakka",
        "chalega",
        "theek hai",
        "thik hai",
        "theek hai kar do",
        "kar do",
        "kardo",
        "order kar do",
        "haan kar do",
        "haan confirm",
        "haan place kar do",
        "haan place karo",
        "haan order kar do",
    }
)

# Patterns for user-stated order caps such as "under 300", "below ₹1,500", "max Rs 400".
MAX_TOTAL_PATTERN = re.compile(
    r"\b(?:under|below|max|maximum|within|upto|up\s+to|at\s+most|less\s+than|budget(?:\s+of)?)\s*"
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)",
    re.IGNORECASE,
)

# Hinglish postfix patterns such as "300 ke andar", "500 se kam", "400 tak".
HINGLISH_MAX_TOTAL_PATTERN = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)\s*(?:₹|rs\.?|inr)?\s*"
    r"(?:ke\s+(?:andar|neeche|niche|under|bhitar)|se\s+kam|tak)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GateState:
    current_turn: int
    pending_confirmation_id: str | None = None
    pending_since_turn: int | None = None
    awaiting_reconfirmation: bool = False
    reconfirmation_since_turn: int | None = None
    reconfirmation_id: str | None = None
    max_total: int | None = None


def normalize_message(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def is_explicit_yes(text: str) -> bool:
    """True only when the entire message is an unambiguous yes with no conditions."""
    return normalize_message(text) in EXPLICIT_YES_PHRASES


def extract_max_total(text: str) -> int | None:
    """Extract an explicit rupee spending cap stated in English or Hinglish, if any."""
    match = MAX_TOTAL_PATTERN.search(text) or HINGLISH_MAX_TOTAL_PATTERN.search(text)
    if not match:
        return None
    raw = match.group(1).replace(",", "")
    value = int(raw)
    return value if value > 0 else None


def can_offer_place_order(state: GateState, user_text: str) -> bool:
    """Allow place_order only after an earlier-turn preview/reconfirmation and an explicit yes."""
    if not state.pending_confirmation_id:
        return False
    if not is_explicit_yes(user_text):
        return False
    if state.awaiting_reconfirmation:
        return (
            state.reconfirmation_since_turn is not None
            and state.reconfirmation_since_turn < state.current_turn
        )
    return (
        state.pending_since_turn is not None
        and state.pending_since_turn < state.current_turn
    )


def filter_tools_for_turn(
    tools: list[ToolSpec], state: GateState, user_text: str
) -> list[ToolSpec]:
    """Hide place_order unless the gate is open for this turn."""
    if can_offer_place_order(state, user_text):
        return tools
    return [t for t in tools if t.name != "place_order"]


def guard_tool_call(
    name: str,
    args: dict[str, Any],
    allowed_names: set[str],
    state: GateState,
    user_text: str,
) -> tuple[dict[str, Any], str | None]:
    """Enforce the confirmation gate and inject any stated max_total before calling /mcp."""
    final_args = dict(args)

    if name == "place_order":
        if "place_order" not in allowed_names or not can_offer_place_order(state, user_text):
            return (
                final_args,
                "Cannot place an order right now. Show the preview and wait for an explicit "
                "yes in a later message.",
            )
        final_args["confirmation_id"] = state.pending_confirmation_id
        if state.awaiting_reconfirmation and state.reconfirmation_id:
            final_args["reconfirmation_id"] = state.reconfirmation_id

    if name not in allowed_names:
        return final_args, f"Tool '{name}' is not available right now."

    if name == "preview_order" and state.max_total is not None:
        # Code enforces the user's stated cap even if the LLM omits or raises it.
        llm_cap = final_args.get("max_total")
        if isinstance(llm_cap, int) and llm_cap > 0:
            final_args["max_total"] = min(llm_cap, state.max_total)
        else:
            final_args["max_total"] = state.max_total

    return final_args, None
