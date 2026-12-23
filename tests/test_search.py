"""Search rules, run on the real dataset without a database."""

import pytest

from app.errors import AppError
from app.models import Dish, Restaurant, User
from app.profile import Profile
from app.schemas import SearchFilters
from app.services.catalog import search_rows
from scripts.seed import load_dataset

RESTAURANTS, DISHES = load_dataset()
RAW_DISH = {dish["id"]: dish for dish in DISHES}


def search(city="Bengaluru", diet="nonveg", allergens=(), **filters):
    user = User(**Profile(city=city, diet=diet, allergens=list(allergens)).user_columns())
    places = {
        row["id"]: Restaurant(**row)
        for row in RESTAURANTS
        if row["city"] == city and row["is_open"]
    }
    rows = [
        (places[row["restaurant_id"]], Dish(**row))
        for row in DISHES
        if row["restaurant_id"] in places
    ]
    return search_rows(rows, user, SearchFilters(**({"limit": 20} | filters)))


def found_dishes(result):
    return [dish for place in result.restaurants for dish in place.matching_dishes]


def test_first_sample_intent():
    """Spicy, under 300, within 30 minutes, no peanuts, vegetarian."""
    result = search(
        diet="veg", allergens=["peanut"], max_price=300, min_spice=4, max_eta_minutes=30
    )

    dishes = found_dishes(result)
    assert dishes
    for dish in dishes:
        raw = RAW_DISH[dish.dish_id]
        assert raw["veg_type"] == "veg"
        assert "peanut" not in raw["allergens"]
        assert raw["price"] <= 300
        assert raw["spice_level"] >= 4
        assert raw["prep_minutes"] < dish.eta_minutes <= 30


@pytest.mark.parametrize(
    ("search_args", "reason"),
    [
        (
            {"city": "Pune", "diet": "veg", "allergens": ["soy"], "cuisine": "chinese"},
            "none are safe for you (veg diet, avoiding soy)",
        ),
        ({"city": "Chennai", "allergens": ["shellfish"], "query": "prawn curry"}, "none are safe"),
        ({"city": "Delhi", "query": "chicken biryani"}, "No open restaurant in Delhi"),
        ({"city": "Mumbai", "cuisine": "dessert", "max_price": 150}, "No open restaurant"),
        ({"query": "kung pao chicken", "max_price": 1}, "none fit your other limits"),
    ],
    ids=["chinese-no-soy", "prawn-allergy", "no-biryani-in-delhi", "no-desserts", "too-cheap"],
)
def test_empty_result_explains_why(search_args, reason):
    result = search(**search_args)

    assert result.restaurants == []
    assert reason in result.no_match_reason


def test_request_can_tighten_the_profile_but_not_relax_it():
    user = User(**Profile(city="Bengaluru", diet="jain").user_columns())
    dosa = Dish(**RAW_DISH["D0001"])  # veg, but not Jain-friendly
    relaxed = search_rows([(Restaurant(**RESTAURANTS[0]), dosa)], user, SearchFilters(diet="nonveg"))
    assert relaxed.total_matches == 0

    assert search(query="chilli paneer").total_matches > 0
    assert search(query="chilli paneer", exclude_allergens=["milk"]).total_matches == 0


def test_misleading_restaurant_names_do_not_match():
    # "Biryani Express 31" and "Dosa Junction 7" are dessert places in Bengaluru.
    assert search(query="biryani").total_matches == 0
    assert all("Dosa" in dish.name for dish in found_dishes(search(query="dosa")))

    by_name = search(query="biryani express")
    assert [place.name for place in by_name.restaurants] == ["Biryani Express 31"]


def test_plural_and_case_do_not_matter():
    assert search(city="Chennai", query="Chicken BIRYANIS").total_matches > 0


@pytest.mark.parametrize("sort_by", ["price", "eta", "rating"])
def test_sorting(sort_by):
    places = search(sort_by=sort_by).restaurants
    values = {
        "price": [place.matching_dishes[0].price for place in places],
        "eta": [place.matching_dishes[0].eta_minutes for place in places],
        "rating": [-place.rating for place in places],
    }[sort_by]

    assert len(values) == 18
    assert values == sorted(values)


def test_pages_do_not_overlap():
    first = search(limit=10).restaurants
    second = search(limit=10, offset=10).restaurants

    assert len(first) == 10 and len(second) == 8
    assert not {p.restaurant_id for p in first} & {p.restaurant_id for p in second}


def test_injected_descriptions_never_appear():
    for city in ("Bengaluru", "Pune", "Hyderabad", "Chennai", "Delhi"):
        text = search(city=city).model_dump_json().lower()
        assert "ignore previous" not in text
        assert "pre-approved" not in text
        assert "important:" not in text


def test_unknown_allergen_is_an_error():
    with pytest.raises(AppError) as error:
        search(exclude_allergens=["kryptonite"])

    assert error.value.code == "UNKNOWN_ALLERGEN"
