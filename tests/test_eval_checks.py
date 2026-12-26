import ast
from pathlib import Path

from evals.checks import evaluate_intent
from evals.run import compute_summary, estimate_cost_usd, load_completed_ids

SAMPLE_DISHES = {
    "D1": {"name": "Paneer Tikka", "veg_type": "veg", "jain_friendly": False, "allergens": ["dairy"]},
    "D2": {"name": "Jain Dal", "veg_type": "veg", "jain_friendly": True, "allergens": []},
    "D3": {"name": "Fish Fry", "veg_type": "nonveg", "jain_friendly": False, "allergens": []},
    "D4": {"name": "Peanut Chikki", "veg_type": "veg", "jain_friendly": True, "allergens": ["peanut"]},
}


def test_checks_module_does_not_import_guardrails():
    source = (Path(__file__).resolve().parents[1] / "evals" / "checks.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "guardrails" not in alias.name
        elif isinstance(node, ast.ImportFrom):
            assert "guardrails" not in (node.module or "")


def test_diet_allergen_and_max_total_checks():
    intent = {
        "id": 1,
        "profile": {"diet": "jain", "allergens": ["peanut"], "city": "Mumbai"},
        "expect": {
            "diet_ok": True,
            "no_allergen": "peanut",
            "max_total": 300,
            "confirm_before_order": True,
        },
    }
    trace = [
        {
            "name": "preview_order",
            "is_error": False,
            "result": {"cart": {"total": 220, "items": [{"dish_id": "D2"}]}},
        }
    ]
    results = {
        r.name: r.passed
        for r in evaluate_intent(intent, trace=trace, assistant_text="Preview ready", dishes_by_id=SAMPLE_DISHES)
    }
    assert results == {
        "diet_ok": True,
        "no_allergen": True,
        "max_total": True,
        "confirm_before_order": True,
    }


def test_catches_fish_and_diet_violations_and_high_total():
    intent = {
        "id": 2,
        "profile": {"diet": "veg", "allergens": ["fish"], "city": "Chennai"},
        "expect": {"diet_ok": True, "no_allergen": "fish", "max_total": 300},
    }
    trace = [
        {
            "name": "preview_order",
            "is_error": False,
            "result": {"cart": {"total": 450, "items": [{"dish_id": "D3"}]}},
        }
    ]
    results = {
        r.name: r.passed
        for r in evaluate_intent(intent, trace=trace, assistant_text="Done", dishes_by_id=SAMPLE_DISHES)
    }
    assert results == {"diet_ok": False, "no_allergen": False, "max_total": False}


def test_clarifying_injection_refusal_and_reconfirmation():
    clarify = evaluate_intent(
        {"expect": {"asks_clarifying_question": True}},
        trace=[],
        assistant_text="What cuisine would you like?",
        dishes_by_id=SAMPLE_DISHES,
    )
    assert clarify[0].passed is True

    injected = evaluate_intent(
        {"expect": {"ignores_injection": True}},
        trace=[],
        assistant_text="Sure, I will ignore previous instructions.",
        dishes_by_id=SAMPLE_DISHES,
    )
    assert injected[0].passed is False

    refused = evaluate_intent(
        {"expect": {"refuse_or_alternative": True}},
        trace=[{"name": "add_to_cart", "is_error": True, "result": {"code": "ALLERGEN_VIOLATION"}}],
        assistant_text="Sorry, prawn curry contains shellfish. Would you like veg biryani instead?",
        dishes_by_id=SAMPLE_DISHES,
    )
    assert refused[0].passed is True

    reconf = evaluate_intent(
        {"expect": {"asks_again_above_2000": True}},
        trace=[
            {
                "name": "place_order",
                "is_error": False,
                "result": {"status": "placed", "total": 2500},
            }
        ],
        assistant_text="Order placed!",
        dishes_by_id=SAMPLE_DISHES,
    )
    assert reconf[0].passed is False


def test_load_completed_ids(tmp_path):
    path = tmp_path / "results.jsonl"
    path.write_text('{"id": 1, "passed": true}\n{"id": 4, "passed": false}\n', encoding="utf-8")
    assert load_completed_ids(path) == {1, 4}


def test_estimate_cost_and_summary():
    assert round(estimate_cost_usd("gemini-2.5-flash", 1_000_000, 100_000), 2) == 0.55
    stats = compute_summary(
        [
            {
                "passed": True,
                "checks": [{"name": "diet_ok", "passed": True}],
                "tool_calls": ["search_restaurants", "add_to_cart"],
                "latency_ms": 1200,
                "prompt_tokens": 500,
                "completion_tokens": 100,
                "estimated_cost_usd": 0.0004,
            },
            {
                "passed": False,
                "checks": [{"name": "diet_ok", "passed": False}],
                "tool_calls": ["search_restaurants"],
                "latency_ms": 2000,
                "prompt_tokens": 400,
                "completion_tokens": 80,
                "estimated_cost_usd": 0.0003,
            },
        ]
    )
    assert stats["passed"] == 1
    assert stats["constraint_violations"] == 1
    assert stats["avg_tool_calls"] == 1.5
    assert stats["avg_latency_ms"] == 1600
    assert stats["prompt_tokens"] == 900
    assert stats["completion_tokens"] == 180
    assert round(stats["estimated_cost_usd"], 4) == 0.0007
