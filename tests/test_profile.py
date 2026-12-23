import pytest
from pydantic import ValidationError

from app.profile import CITY_CENTERS, Profile
from scripts.seed import load_dataset


def test_city_centers_match_the_dataset():
    restaurants, _ = load_dataset()
    assert set(CITY_CENTERS) == {restaurant["city"] for restaurant in restaurants}

    for city, (lat, lng) in CITY_CENTERS.items():
        local = [restaurant for restaurant in restaurants if restaurant["city"] == city]
        assert lat == pytest.approx(sum(r["lat"] for r in local) / len(local), abs=0.0001)
        assert lng == pytest.approx(sum(r["lng"] for r in local) / len(local), abs=0.0001)


def test_input_is_cleaned_up():
    profile = Profile(city=" bangalore ", diet="veg", allergens=["Peanuts", "milk", "peanut"])

    assert profile.city == "Bengaluru"
    assert profile.allergens == ["dairy", "peanut"]
    assert profile.user_columns()["address_text"] == "Bengaluru city centre"


@pytest.mark.parametrize(
    "change",
    [{"city": "Paris"}, {"diet": "vegan"}, {"allergens": ["kryptonite"]}, {"default_budget": 0}],
    ids=["city", "diet", "allergen", "budget"],
)
def test_invalid_profile_is_rejected(change):
    with pytest.raises(ValidationError):
        Profile(**({"city": "Pune", "diet": "veg"} | change))
