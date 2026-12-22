import pytest
from pydantic import ValidationError

from scripts.seed import load_dataset, validate


@pytest.fixture(scope="module")
def dataset():
    return load_dataset()


def test_dataset_has_the_expected_contents(dataset):
    restaurants, dishes = dataset

    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert sum(not restaurant["is_open"] for restaurant in restaurants) == 9
    assert min(dish["spice_level"] for dish in dishes) == 0


@pytest.mark.parametrize(
    "change",
    [{"price": "300"}, {"spice_level": 6}, {"allergens": ["kryptonite"]}, {"surprise": 1}],
    ids=["text-price", "spice-6", "unknown-allergen", "extra-field"],
)
def test_invalid_dish_is_rejected(dataset, change):
    restaurants, dishes = dataset

    with pytest.raises(ValidationError):
        validate(restaurants, [dishes[0] | change])


def test_repeated_id_is_rejected(dataset):
    restaurants, dishes = dataset

    with pytest.raises(ValueError, match="repeated id"):
        validate(restaurants, [dishes[0], dishes[0]])


def test_dish_with_unknown_restaurant_is_rejected(dataset):
    restaurants, dishes = dataset

    with pytest.raises(ValueError, match="unknown restaurant"):
        validate(restaurants, [dishes[0] | {"restaurant_id": "R999"}])
