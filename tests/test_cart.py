"""Cart rules, using the real dataset. R001 (Bengaluru) has dishes D0001 to D0025."""

import pytest

from app.errors import AppError
from app.models import Restaurant, User
from app.profile import Profile
from app.schemas import AddToCart
from app.services.cart import add_to_cart, clear_cart, view_cart

pytestmark = pytest.mark.anyio

DOSA = "D0001"  # veg, not Jain, no allergens, ₹343
CHICKEN = "D0002"  # nonveg
IDLI = "D0005"  # veg, no allergens, ₹286
LEMON_RICE = "D0010"  # veg, peanut
OTHER_PLACE = "D0451"  # R019, also in Bengaluru
CLOSED_PLACE = "D0301"  # R013, which is closed


@pytest.fixture
async def make_user(session):
    async def make(**profile):
        profile = {"city": "Bengaluru", "diet": "nonveg"} | profile
        user = User(kind="eval", **Profile(**profile).user_columns())
        session.add(user)
        await session.commit()
        return user

    return make


async def add(session, user, dish_id, **options):
    return (await add_to_cart(session, user, AddToCart(dish_id=dish_id, **options))).cart


async def refusal(session, user, dish_id, enforce_city=False, **options):
    with pytest.raises(AppError) as error:
        await add_to_cart(session, user, AddToCart(dish_id=dish_id, **options), enforce_city)
    # A real request ends here. The test goes on, so undo the change and reload the user.
    await session.rollback()
    await session.refresh(user)
    return error.value.code


def quantities(cart):
    return {line.dish_id: line.quantity for line in cart.items}


async def test_add_change_and_remove(session, make_user):
    user = await make_user()

    await add(session, user, DOSA)
    cart = await add(session, user, IDLI, quantity=2)
    assert quantities(cart) == {DOSA: 1, IDLI: 2}
    assert cart.total == 343 + 2 * 286

    await add(session, user, DOSA)  # "add" increases
    cart = await add(session, user, IDLI, quantity=5, mode="set")  # "set" replaces
    assert quantities(cart) == {DOSA: 2, IDLI: 5}

    await add(session, user, DOSA, quantity=0, mode="set")
    saved = await view_cart(session, user)
    assert quantities(saved) == {IDLI: 5}
    assert saved.restaurant_id == "R001"


async def test_unsafe_or_impossible_dishes_are_refused(session, make_user):
    veg = await make_user(diet="veg", allergens=["peanut"])

    assert await refusal(session, veg, CHICKEN) == "DIET_VIOLATION"
    assert await refusal(session, veg, LEMON_RICE) == "ALLERGEN_VIOLATION"
    assert await refusal(session, veg, CLOSED_PLACE) == "RESTAURANT_CLOSED"
    assert await refusal(session, veg, "D9999") == "DISH_NOT_FOUND"
    # A request cannot relax the profile.
    assert await refusal(session, veg, CHICKEN, diet="nonveg") == "DIET_VIOLATION"
    assert (await view_cart(session, veg)).items == []


async def test_quantity_limits(session, make_user):
    user = await make_user()

    assert await refusal(session, user, DOSA, quantity=0) == "INVALID_QUANTITY"
    assert await refusal(session, user, DOSA, quantity=-1, mode="set") == "INVALID_QUANTITY"
    assert await refusal(session, user, DOSA, quantity=51) == "INVALID_QUANTITY"
    # "Make it two" with an empty cart has nothing to change.
    assert await refusal(session, user, DOSA, quantity=2, mode="set") == "NOT_IN_CART"

    await add(session, user, DOSA, quantity=50)
    assert await refusal(session, user, DOSA) == "INVALID_QUANTITY"


async def test_one_restaurant_per_cart(session, make_user):
    user = await make_user()
    await add(session, user, DOSA)

    assert await refusal(session, user, OTHER_PLACE) == "DIFFERENT_RESTAURANT"
    assert quantities(await view_cart(session, user)) == {DOSA: 1}

    cart = await add(session, user, OTHER_PLACE, replace_cart=True)
    assert quantities(cart) == {OTHER_PLACE: 1}
    assert cart.restaurant_id == "R019"


async def test_limits_from_chat_stay_until_the_cart_is_cleared(session, make_user):
    user = await make_user()
    cart = await add(session, user, LEMON_RICE)
    assert cart.warnings == []

    # The user now rules out peanuts, which are already in the cart.
    cart = await add(session, user, DOSA, exclude_allergens=["peanuts"], diet="veg")
    assert cart.effective_allergens == ["peanut"]
    assert ["contains peanut" in warning for warning in cart.warnings] == [True]

    # Removing everything must not forget the limits: swapping a dish does exactly that.
    await add(session, user, LEMON_RICE, quantity=0, mode="set")
    await add(session, user, DOSA, quantity=0, mode="set")
    assert await refusal(session, user, LEMON_RICE) == "ALLERGEN_VIOLATION"
    assert await refusal(session, user, CHICKEN) == "DIET_VIOLATION"

    await clear_cart(session, user)
    assert (await add(session, user, LEMON_RICE)).effective_allergens == []


async def test_other_city_warns_unless_enforced(session, make_user):
    user = await make_user(city="Mumbai")

    assert await refusal(session, user, DOSA, enforce_city=True) == "OUT_OF_DELIVERY_AREA"
    cart = await add(session, user, DOSA)
    assert cart.warnings == ["Chaat Hub 1 is in Bengaluru, but you are in Mumbai."]


async def test_restaurant_closing_later_shows_a_warning(session, make_user):
    user = await make_user()
    await add(session, user, DOSA)
    (await session.get(Restaurant, "R001")).is_open = False
    await session.commit()

    assert "is closed" in (await view_cart(session, user)).warnings[0]


async def test_api_keeps_carts_separate(make_client):
    asha, ravi = make_client(), make_client()
    for client in (asha, ravi):
        token = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
        client.headers["Authorization"] = f"Bearer {token}"

    added = await asha.post("/api/cart/items", json={"dish_id": DOSA})
    refused = await asha.post("/api/cart/items", json={"dish_id": CHICKEN})

    assert added.status_code == 200
    assert (refused.status_code, refused.json()["code"]) == (422, "DIET_VIOLATION")
    assert (await asha.get("/api/cart")).json()["total"] == 343
    assert (await ravi.get("/api/cart")).json()["items"] == []
    assert (await asha.delete("/api/cart")).json()["items"] == []
