from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.errors import AppError
from app.models import Confirmation, Dish, Order, Restaurant
from app.schemas import AddToCart
from app.services.cart import add_to_cart
from app.services.orders import preview_order

pytestmark = pytest.mark.anyio

DOSA = "D0001"  # R001 in Bengaluru, ₹343
LEMON_RICE = "D0010"  # R001, contains peanut, ₹228


async def refusal(session, user, **options):
    with pytest.raises(AppError) as error:
        await preview_order(session, user, **options)
    await session.rollback()
    await session.refresh(user)
    return error.value.code


async def test_preview_shows_the_bill_and_creates_no_order(session, make_user):
    user = await make_user(address="12 MG Road", default_budget=500)
    await add_to_cart(session, user, AddToCart(dish_id=DOSA))

    preview = await preview_order(session, user)

    assert preview.cart.total == 343
    assert preview.delivery_address == "12 MG Road"
    assert not preview.over_budget and not preview.requires_reconfirmation
    assert preview.warnings == []
    left = preview.expires_at - datetime.now(UTC)
    assert timedelta(minutes=9) < left <= timedelta(minutes=10)

    saved = await session.get(Confirmation, preview.confirmation_id)
    assert (saved.user_id, saved.total, saved.status) == (user.id, 343, "active")
    assert await session.scalar(select(func.count()).select_from(Order)) == 0


async def test_stated_limit_is_strict(session, make_user):
    user = await make_user()
    assert await refusal(session, user) == "CART_EMPTY"
    await add_to_cart(session, user, AddToCart(dish_id=DOSA))

    assert await refusal(session, user, max_total=342) == "MAX_TOTAL_EXCEEDED"
    assert await session.scalar(select(func.count()).select_from(Confirmation)) == 0

    assert (await preview_order(session, user, max_total=343)).cart.total == 343


@pytest.mark.parametrize(("price", "again"), [(1000, False), (1001, True)])
async def test_reconfirmation_is_needed_only_above_2000(session, make_user, price, again):
    user = await make_user(default_budget=500)
    (await session.get(Dish, DOSA)).price = price
    await add_to_cart(session, user, AddToCart(dish_id=DOSA, quantity=2))

    preview = await preview_order(session, user)

    assert preview.requires_reconfirmation is again
    assert preview.over_budget
    assert preview.warnings == [f"₹{price * 2} is over the usual budget of ₹500."]


async def test_cart_that_became_unsafe_or_closed_is_refused(session, make_user):
    user = await make_user()
    await add_to_cart(session, user, AddToCart(dish_id=LEMON_RICE))

    # The allergy is added to the profile after the dish was put in the cart.
    user.allergens = ["peanut"]
    await session.commit()
    assert await refusal(session, user) == "ALLERGEN_VIOLATION"

    user.allergens = []
    (await session.get(Restaurant, "R001")).is_open = False
    await session.commit()
    assert await refusal(session, user) == "RESTAURANT_CLOSED"


async def test_other_city_warns_unless_enforced(session, make_user):
    user = await make_user(city="Pune")
    await add_to_cart(session, user, AddToCart(dish_id=DOSA))

    assert "is in Bengaluru" in (await preview_order(session, user)).warnings[0]
    assert await refusal(session, user, enforce_city=True) == "OUT_OF_DELIVERY_AREA"


async def test_api(make_client):
    client = make_client()
    token = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    await client.post("/api/cart/items", json={"dish_id": DOSA})

    preview = await client.post("/api/orders/preview")
    refused = await client.post("/api/orders/preview", json={"max_total": 300})

    assert preview.status_code == 200
    assert preview.json()["confirmation_id"].startswith("cnf_")
    assert (refused.status_code, refused.json()["code"]) == (422, "MAX_TOTAL_EXCEEDED")
