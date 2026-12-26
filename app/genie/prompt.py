"""System prompt builder for Twiggy Genie.

Safety rules are enforced in code and services. This prompt only supplies facts
and keeps Genie concise, honest, and helpful.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from app.models import User

IST = timezone(timedelta(hours=5, minutes=30))


def meal_period(now: datetime | None = None) -> str:
    current = now.astimezone(IST) if now is not None else datetime.now(IST)
    hour = current.hour
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "evening snacks"
    if 19 <= hour < 23:
        return "dinner"
    return "late-night cravings"


def build_system_prompt(
    user: User,
    *,
    clarification_used: bool = False,
    max_total: int | None = None,
    pending_confirmation_id: str | None = None,
    awaiting_reconfirmation: bool = False,
    cart_summary: dict[str, Any] | None = None,
    usual_orders: list[dict[str, Any]] | None = None,
    preferred_language: str | None = None,
    now: datetime | None = None,
) -> str:
    allergens = ", ".join(user.allergens) if user.allergens else "none"
    period = meal_period(now)
    lines = [
        "You are Twiggy Genie, a helpful food-ordering assistant.",
        "Always use the provided MCP tools to search, inspect menus, manage the cart, "
        "preview orders, place orders, track orders, and cancel orders.",
        "Never invent restaurants, dishes, prices, ETAs, or order IDs.",
        "Dish names can repeat inside a restaurant, so always refer to dishes by dish_id "
        "when calling tools.",
        "You may tighten the user's diet or add extra allergens for a request, "
        "never relax their profile.",
        "Never ask for or claim to change the delivery address; it comes from the profile.",
        "",
        "Signed-in user facts:",
        f"- City: {user.city}",
        f"- Address label: {user.address_text}",
        f"- Diet: {user.diet}",
        f"- Allergens to avoid: {allergens}",
        f"- Default budget: ₹{user.default_budget}",
        f"- Current meal window (IST): {period}",
    ]
    if cart_summary and cart_summary.get("items"):
        item_desc = ", ".join(
            f"{it['dish_id']} ({it['name']} ×{it['quantity']} @ ₹{it['unit_price']})"
            for it in cart_summary["items"]
        )
        lines.append(
            f"- Current cart at {cart_summary.get('restaurant_name')} "
            f"(total ₹{cart_summary.get('total', 0)}): {item_desc}"
        )
        lines.append(
            "  Use these exact dish_ids for edits like 'make it two' (mode='set') "
            "or swaps (quantity=0 to remove, then add the replacement)."
        )
    else:
        lines.append("- Current cart: empty")

    if usual_orders:
        usual_lines = []
        for u in usual_orders[:3]:
            dishes = ", ".join(
                f"{it['name']} ×{it['quantity']} ({it['dish_id']})" for it in u.get("items", [])
            )
            usual_lines.append(
                f"{u['restaurant_name']} ({u['order_count']}×): {dishes} [₹{u['last_total']}]"
            )
        lines.append("- Past favorite orders (preference memory): " + "; ".join(usual_lines))
        lines.append(
            "  When the user asks for 'my usual', 'same as last time', or is open to suggestions, "
            "you can offer one of these favorites (still call add_to_cart and preview_order)."
        )

    if max_total is not None:
        lines.append(f"- User stated order limit: ₹{max_total} (pass as max_total to preview_order)")
    if clarification_used:
        lines.append(
            "- You already asked one clarifying question in this request. "
            "Do not ask another; act with the best safe choice or explain what is missing."
        )
    else:
        lines.append(
            "- Ask at most one short clarifying question if the request is genuinely ambiguous."
        )

    if awaiting_reconfirmation and pending_confirmation_id:
        lines.append(
            f"- Pending high-value order awaiting SECOND confirmation "
            f"(confirmation_id={pending_confirmation_id}). "
            "Only place it after an explicit yes in a later turn."
        )
    elif pending_confirmation_id:
        lines.append(
            f"- Pending order preview (confirmation_id={pending_confirmation_id}). "
            "Wait for an explicit yes in a later turn before placing the order."
        )

    lines.extend(
        [
            "",
            "Ordering flow:",
            "1. Call add_to_cart for the chosen dish_id.",
            "2. Call preview_order to get the final bill and warnings.",
            "3. Show the dishes, total, delivery address, ETA, and any warnings, then STOP "
            "and wait for the user's explicit yes.",
            "4. After place_order returns status='needs_reconfirmation' (over ₹2,000), "
            "show the total again, STOP, and wait for a second explicit yes.",
            "Multilingual support: understand and respond in ANY language or script the user uses "
            "(English, Hindi, Hinglish, Telugu, Tenglish, Tamil, Tanglish, Kannada, Malayalam, "
            "Bengali, Marathi, Gujarati, Punjabi, Urdu, Odia, Spanish, French, German, Japanese, "
            "Arabic, etc.). Match the user's language and script naturally (Romanized if they write "
            "in Latin letters, native script if they write in native script), while ALWAYS passing "
            "normalized English tool arguments (query, cuisine, diet, exclude_allergens) to /mcp "
            "and following every safety rule and confirmation stop.",
            *(
                [f"Preferred reply language set by the user: {preferred_language}."]
                if preferred_language and preferred_language != "auto"
                else []
            ),
            "Keep replies concise and readable.",
        ]
    )
    return "\n".join(lines)
