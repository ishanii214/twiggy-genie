import pytest

from app.models import Cart, CartItem, Dish, User
from app.services.orders import cart_fingerprint


def fingerprint(items=(("D1", 2, 100), ("D2", 1, 50)), user=None, cart=None):
    user_fields = {"diet": "veg", "allergens": [], "address_text": "Pune"} | (user or {})
    cart_fields = {"restaurant_id": "R1", "extra_allergens": []} | (cart or {})
    pairs = [
        (CartItem(dish_id=dish_id, quantity=quantity), Dish(id=dish_id, price=price))
        for dish_id, quantity, price in items
    ]
    return cart_fingerprint(User(**user_fields), Cart(**cart_fields), pairs)


def test_same_cart_has_the_same_fingerprint_in_any_order():
    assert fingerprint() == fingerprint(items=(("D2", 1, 50), ("D1", 2, 100)))


@pytest.mark.parametrize(
    "change",
    [
        {"items": (("D1", 3, 100), ("D2", 1, 50))},
        {"items": (("D1", 2, 101), ("D2", 1, 50))},
        {"items": (("D1", 2, 100),)},
        {"cart": {"restaurant_id": "R2"}},
        {"user": {"address_text": "221B Baker Street"}},
        {"user": {"diet": "jain"}},
        {"user": {"allergens": ["soy"]}},
        {"cart": {"extra_allergens": ["soy"]}},
    ],
    ids=["quantity", "price", "dish", "restaurant", "address", "diet", "allergy", "chat-allergy"],
)
def test_any_change_gives_a_new_fingerprint(change):
    assert fingerprint(**change) != fingerprint()
