from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.errors import AppError
from app.models import Confirmation, Dish, Order, OrderItem, Restaurant
from app.schemas import AddToCart
from app.services.cart import add_to_cart, view_cart
from app.services.orders import place_order, preview_order

pytestmark = pytest.mark.anyio

DOSA = "D0001"  # R001 in Bengaluru, ₹343


async def confirm(session, user, quantity=1, price=None):
    """Fill the cart and preview it. Returns the confirmation id."""
    if price:
        (await session.get(Dish, DOSA)).price = price
    await add_to_cart(session, user, AddToCart(dish_id=DOSA, quantity=quantity))
    return (await preview_order(session, user)).confirmation_id


async def refusal(session, user, *ids):
    await session.refresh(user)  # a rollback for one user also expires the others
    with pytest.raises(AppError) as error:
        await place_order(session, user, *ids)
    await session.rollback()
    await session.refresh(user)
    return error.value


async def order_count(session):
    return await session.scalar(select(func.count()).select_from(Order))


async def test_order_is_placed_once(session, make_user):
    user = await make_user(address="12 MG Road")
    confirmation_id = await confirm(session, user, quantity=2)

    placed = await place_order(session, user, confirmation_id)

    assert (placed.status, placed.order_status, placed.total) == ("placed", "PLACED", 686)
    order = await session.get(Order, placed.order_id)
    assert (order.user_id, order.delivery_address) == (user.id, "12 MG Road")
    item = await session.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    assert (item.dish_name, item.unit_price, item.quantity) == ("Mysore Masala Dosa", 343, 2)
    assert (await view_cart(session, user)).items == []

    again = await refusal(session, user, confirmation_id)
    assert (again.code, again.details) == ("CONFIRMATION_USED", {"order_id": placed.order_id})
    assert await order_count(session) == 1


async def test_only_a_live_confirmation_of_the_same_user_works(session, make_user):
    asha, ravi = await make_user(), await make_user()
    ashas_id = await confirm(session, asha)
    await add_to_cart(session, ravi, AddToCart(dish_id=DOSA))

    assert (await refusal(session, asha, "cnf_made_up")).code == "CONFIRMATION_INVALID"
    assert (await refusal(session, ravi, ashas_id)).code == "CONFIRMATION_INVALID"

    (await session.get(Confirmation, ashas_id)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    assert (await refusal(session, asha, ashas_id)).code == "CONFIRMATION_EXPIRED"
    assert await order_count(session) == 0


async def test_changes_after_the_preview_stop_the_order(session, make_user):
    user = await make_user()
    confirmation_id = await confirm(session, user)

    await add_to_cart(session, user, AddToCart(dish_id=DOSA))
    assert (await refusal(session, user, confirmation_id)).code == "CART_CHANGED"
    await add_to_cart(session, user, AddToCart(dish_id=DOSA, quantity=1, mode="set"))

    user.address_text = "221B Baker Street"
    await session.commit()
    assert (await refusal(session, user, confirmation_id)).code == "CART_CHANGED"
    user.address_text = "Bengaluru city centre"

    restaurant = await session.get(Restaurant, "R001")
    restaurant.is_open = False
    await session.commit()
    assert (await refusal(session, user, confirmation_id)).code == "RESTAURANT_CLOSED"
    assert await order_count(session) == 0


async def test_exactly_2000_needs_one_confirmation(session, make_user):
    user = await make_user()
    confirmation_id = await confirm(session, user, price=2000)

    assert (await place_order(session, user, confirmation_id)).status == "placed"


async def test_above_2000_needs_a_second_confirmation(session, make_user):
    user = await make_user()
    confirmation_id = await confirm(session, user, price=2001)

    # Guessing the second id before it was issued must not work.
    early = await refusal(session, user, confirmation_id, "rcf_guess")
    assert early.code == "RECONFIRMATION_INVALID"

    first = await place_order(session, user, confirmation_id)
    repeated = await place_order(session, user, confirmation_id)
    assert first.status == repeated.status == "needs_reconfirmation"
    assert first.order_id is None
    assert first.reconfirmation_id == repeated.reconfirmation_id
    assert await order_count(session) == 0

    wrong = await refusal(session, user, confirmation_id, "rcf_wrong")
    assert wrong.code == "RECONFIRMATION_INVALID"

    placed = await place_order(session, user, confirmation_id, first.reconfirmation_id)
    assert (placed.status, placed.total) == ("placed", 2001)
    reused = await refusal(session, user, confirmation_id, first.reconfirmation_id)
    assert reused.code == "CONFIRMATION_USED"
    assert await order_count(session) == 1


async def test_second_confirmation_does_not_cover_a_changed_cart(session, make_user):
    user = await make_user()
    confirmation_id = await confirm(session, user, price=2001)
    second_id = (await place_order(session, user, confirmation_id)).reconfirmation_id

    await add_to_cart(session, user, AddToCart(dish_id=DOSA))

    assert (await refusal(session, user, confirmation_id, second_id)).code == "CART_CHANGED"


async def test_api(make_client):
    client = make_client()
    token = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    await client.post("/api/cart/items", json={"dish_id": DOSA})
    confirmation_id = (await client.post("/api/orders/preview")).json()["confirmation_id"]

    placed = await client.post("/api/orders", json={"confirmation_id": confirmation_id})
    again = await client.post("/api/orders", json={"confirmation_id": confirmation_id})

    assert (placed.status_code, placed.json()["status"]) == (200, "placed")
    assert (again.status_code, again.json()["code"]) == (409, "CONFIRMATION_USED")
    assert (await client.post("/api/orders", json={})).status_code == 422
