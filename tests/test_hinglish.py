from types import SimpleNamespace

import pytest

from app.genie.gate import extract_max_total, is_explicit_yes
from app.genie.prompt import build_system_prompt


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("300 ke andar veg biryani dikhao", 300),
        ("₹500 se kam kuch teekha chahiye", 500),
        ("400 tak dosa chalega", 400),
        ("250 ke neeche dessert bhejo", 250),
        ("1,200 ke andar dinner", 1200),
        ("do masala dosa bhejo", None),
    ],
)
def test_hinglish_max_total(text, expected):
    assert extract_max_total(text) == expected


@pytest.mark.parametrize(
    "text",
    ["haan ji", "bilkul", "pakka", "chalega", "haan place karo", "theek hai kar do"],
)
def test_hinglish_explicit_yes_accepts(text):
    assert is_explicit_yes(text) is True


@pytest.mark.parametrize(
    "text",
    ["haan par do kar do", "haan lekin address badlo", "nahi abhi nahi", "haan aur coke add karo"],
)
def test_hinglish_explicit_yes_rejects_conditional(text):
    assert is_explicit_yes(text) is False


def test_prompt_includes_hinglish_guidance():
    user = SimpleNamespace(
        city="Pune",
        address_text="Pune city centre",
        diet="veg",
        allergens=["peanut"],
        default_budget=500,
    )
    prompt = build_system_prompt(user)
    assert "Multilingual support:" in prompt
    assert "Hinglish" in prompt
    assert "ANY language" in prompt
