"""Diet and allergen rules. Pure functions: no database, no network, no LLM."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from app.models import Dish

Diet = Literal["jain", "veg", "eggetarian", "nonveg"]

# Strictest first. Each diet allows everything the one before it allows, and more.
DIETS_BY_STRICTNESS: tuple[Diet, ...] = ("jain", "veg", "eggetarian", "nonveg")

ALLOWED_VEG_TYPES = {
    "jain": {"veg"},  # the dish must also be marked jain_friendly
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}

ALLERGENS = {"dairy", "egg", "fish", "gluten", "peanut", "shellfish", "soy", "tree_nut"}

ALLERGEN_ALIASES = {
    "peanuts": {"peanut"},
    "eggs": {"egg"},
    "tree_nuts": {"tree_nut"},
    "nut": {"peanut", "tree_nut"},  # unclear which kind, so avoid both
    "nuts": {"peanut", "tree_nut"},
    "milk": {"dairy"},
    "lactose": {"dairy"},
    "wheat": {"gluten"},
    "soya": {"soy"},
    "shrimp": {"shellfish"},
    "prawn": {"shellfish"},
    "prawns": {"shellfish"},
    "crab": {"shellfish"},
}

# Matches "Fish Fry" and "Kingfish Curry", but not "Shellfish Platter".
FISH_IN_NAME = re.compile(r"(?<!shell)fish", re.IGNORECASE)


class UnknownAllergenError(ValueError):
    def __init__(self, name: str):
        super().__init__(f"Unknown allergen '{name}'. Use one of: {', '.join(sorted(ALLERGENS))}")


@dataclass(frozen=True)
class Violation:
    code: Literal["DIET_VIOLATION", "ALLERGEN_VIOLATION"]
    message: str


def normalize_allergens(names: Iterable[str]) -> set[str]:
    """Turn user wording into our allergen names.

    An unknown name is an error. Ignoring it would leave the user believing
    they are protected when they are not.
    """
    result: set[str] = set()
    for name in names:
        key = re.sub(r"[\s_-]+", "_", name.strip().lower())
        if key in ALLERGENS:
            result.add(key)
        elif key in ALLERGEN_ALIASES:
            result |= ALLERGEN_ALIASES[key]
        else:
            raise UnknownAllergenError(name)
    return result


def stricter_diet(profile: Diet, requested: Diet | None) -> Diet:
    """Combine the profile with a chat request. The result is never looser than the profile."""
    if requested is None:
        return profile
    return min(profile, requested, key=DIETS_BY_STRICTNESS.index)


def dish_allergens(dish: Dish) -> set[str]:
    """The dataset's tags, plus fish, which the dataset does not tag."""
    allergens = set(dish.allergens)
    if FISH_IN_NAME.search(dish.name):
        allergens.add("fish")
    return allergens


def check_dish(dish: Dish, diet: Diet, avoid: set[str]) -> list[Violation]:
    """Return every reason this dish is unsafe. An empty list means it is safe.

    `avoid` must come from normalize_allergens().
    """
    violations = []

    fits_diet = dish.veg_type in ALLOWED_VEG_TYPES[diet]
    if diet == "jain":
        fits_diet = fits_diet and dish.jain_friendly
    if not fits_diet:
        violations.append(
            Violation("DIET_VIOLATION", f"{dish.name} does not fit a {diet} diet")
        )

    found = dish_allergens(dish) & avoid
    if found:
        violations.append(
            Violation("ALLERGEN_VIOLATION", f"{dish.name} contains {', '.join(sorted(found))}")
        )

    return violations
