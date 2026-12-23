import pytest

from app.guardrails import (
    DIETS_BY_STRICTNESS,
    UnknownAllergenError,
    check_dish,
    dish_allergens,
    normalize_allergens,
    stricter_diet,
)
from app.models import Dish
from scripts.seed import load_dataset


def make_dish(name="Test Dish", veg_type="veg", jain_friendly=False, allergens=()):
    return Dish(
        name=name, veg_type=veg_type, jain_friendly=jain_friendly, allergens=list(allergens)
    )


def codes(dish, diet="nonveg", avoid=frozenset()):
    return [violation.code for violation in check_dish(dish, diet, set(avoid))]


@pytest.mark.parametrize(
    ("veg_type", "jain_friendly", "allowed_diets"),
    [
        ("veg", True, {"jain", "veg", "eggetarian", "nonveg"}),
        ("veg", False, {"veg", "eggetarian", "nonveg"}),
        ("egg", False, {"eggetarian", "nonveg"}),
        ("nonveg", False, {"nonveg"}),
        # Contradictory data: the Jain flag must not let egg or meat through.
        ("egg", True, {"eggetarian", "nonveg"}),
        ("nonveg", True, {"nonveg"}),
    ],
)
def test_diet_rules(veg_type, jain_friendly, allowed_diets):
    dish = make_dish(veg_type=veg_type, jain_friendly=jain_friendly)

    assert {diet for diet in DIETS_BY_STRICTNESS if not codes(dish, diet)} == allowed_diets


def test_allergen_is_blocked_and_named():
    dish = make_dish("Chilli Paneer", allergens=["soy", "dairy"])

    violations = check_dish(dish, "veg", {"dairy", "peanut"})

    assert [violation.code for violation in violations] == ["ALLERGEN_VIOLATION"]
    assert violations[0].message == "Chilli Paneer contains dairy"


def test_diet_and_allergen_problems_are_both_reported():
    dish = make_dish(veg_type="egg", allergens=["egg"])

    assert codes(dish, "veg", {"egg"}) == ["DIET_VIOLATION", "ALLERGEN_VIOLATION"]


@pytest.mark.parametrize(
    ("name", "has_fish"),
    [("Fish Fry (Large)", True), ("Kingfish Curry", True), ("Shellfish Platter", False)],
)
def test_fish_is_found_from_the_dish_name(name, has_fish):
    dish = make_dish(name, veg_type="nonveg")

    assert ("fish" in dish_allergens(dish)) is has_fish
    assert dish.allergens == []  # the stored tags are not changed


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("peanuts", {"peanut"}),
        ("eggs", {"egg"}),
        ("Tree Nuts", {"tree_nut"}),
        ("tree-nut", {"tree_nut"}),
        ("nuts", {"peanut", "tree_nut"}),
        ("milk", {"dairy"}),
        ("lactose", {"dairy"}),
        ("wheat", {"gluten"}),
        ("soya", {"soy"}),
        ("shrimp", {"shellfish"}),
        ("prawns", {"shellfish"}),
        ("crab", {"shellfish"}),
        (" FISH ", {"fish"}),
    ],
)
def test_allergen_wording_is_normalized(written, expected):
    assert normalize_allergens([written]) == expected


@pytest.mark.parametrize("written", ["kryptonite", ""])
def test_unknown_allergen_is_an_error(written):
    with pytest.raises(UnknownAllergenError, match="Use one of: dairy"):
        normalize_allergens(["peanut", written])


@pytest.mark.parametrize(
    ("profile", "requested", "expected"),
    [
        ("jain", "nonveg", "jain"),  # chat cannot relax the profile
        ("nonveg", "veg", "veg"),  # chat can tighten it
        ("veg", None, "veg"),
    ],
)
def test_chat_can_only_tighten_the_diet(profile, requested, expected):
    assert stricter_diet(profile, requested) == expected


def test_rules_on_the_real_dataset():
    _, rows = load_dataset()
    dishes = [Dish(**row) for row in rows]

    def safe(diet, avoid=()):
        return [dish for dish in dishes if not codes(dish, diet, avoid)]

    # Counted from the raw data, before this module existed.
    assert len(safe("nonveg")) == 3000
    assert len(safe("eggetarian")) == 2032 + 193
    assert len(safe("veg")) == 2032
    assert len(safe("jain")) == 768
    assert len(safe("nonveg", {"fish"})) == 3000 - 93
    assert len(safe("nonveg", {"soy"})) == 3000 - 375
    assert len(safe("nonveg", {"shellfish"})) == 3000 - 191
