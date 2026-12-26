from datetime import UTC, datetime
from types import SimpleNamespace

from app.api.chat import _summarize_tool_calls
from app.genie.prompt import build_system_prompt, meal_period


def _user():
    return SimpleNamespace(
        city="Bengaluru",
        address_text="Indiranagar",
        diet="veg",
        allergens=["peanut"],
        default_budget=500,
    )


def test_meal_period_ist():
    # 03:30 UTC == 09:00 IST (breakfast)
    assert meal_period(datetime(2026, 12, 26, 3, 30, tzinfo=UTC)) == "breakfast"
    # 07:30 UTC == 13:00 IST (lunch)
    assert meal_period(datetime(2026, 12, 26, 7, 30, tzinfo=UTC)) == "lunch"
    # 11:30 UTC == 17:00 IST (evening snacks)
    assert meal_period(datetime(2026, 12, 26, 11, 30, tzinfo=UTC)) == "evening snacks"
    # 14:30 UTC == 20:00 IST (dinner)
    assert meal_period(datetime(2026, 12, 26, 14, 30, tzinfo=UTC)) == "dinner"
    # 18:30 UTC == 00:00 IST (late-night cravings)
    assert meal_period(datetime(2026, 12, 26, 18, 30, tzinfo=UTC)) == "late-night cravings"


def test_prompt_injects_cart_dish_ids_and_usual_orders():
    prompt = build_system_prompt(
        _user(),
        cart_summary={
            "restaurant_name": "Dosa Hub",
            "total": 180,
            "items": [{"dish_id": "D0042", "name": "Masala Dosa", "quantity": 1, "unit_price": 180}],
        },
        usual_orders=[
            {
                "restaurant_name": "Meghana Foods",
                "order_count": 3,
                "last_total": 320,
                "items": [{"dish_id": "D0101", "name": "Veg Biryani", "quantity": 1}],
            }
        ],
        now=datetime(2026, 12, 26, 14, 30, tzinfo=UTC),
    )
    assert "D0042" in prompt
    assert "Masala Dosa ×1" in prompt
    assert "Meghana Foods (3×)" in prompt
    assert "D0101" in prompt
    assert "Current meal window (IST): dinner" in prompt


def test_summarize_tool_calls_preserves_dish_ids():
    summary = _summarize_tool_calls(
        [
            {
                "name": "search_restaurants",
                "is_error": False,
                "result": {
                    "restaurants": [
                        {
                            "matching_dishes": [
                                {"dish_id": "D0009", "name": "Paneer Roll", "price": 160}
                            ]
                        }
                    ]
                },
            },
            {
                "name": "add_to_cart",
                "is_error": False,
                "result": {"cart": {"items": [{"dish_id": "D0009", "quantity": 1}]}},
            },
        ]
    )
    assert "D0009=Paneer Roll ₹160" in summary
    assert "cart: D0009×1" in summary
