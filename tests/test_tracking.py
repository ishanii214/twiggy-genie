from datetime import UTC, datetime, timedelta

import pytest

from app.errors import AppError
from app.models import Order
from app.schemas import AddToCart
from app.services.cart import add_to_cart
from app.services.orders import place_order, preview_order
from app.services.tracking import cancel_order, track_order

pytestmark = pytest.mark.anyio


async def order_placed(session, user, seconds_ago=0):
    await add_to_cart(session, user, AddToCart(dish_id="D0001"))
    preview = await preview_order(session, user)
    order_id = (await place_order(session, user, preview.confirmation_id)).order_id
    order = await session.get(Order, order_id)
    order.placed_at = datetime.now(UTC) - timedelta(seconds=seconds_ago)
    await session.commit()
    return order_id


async def refusal(call, *args):
    with pytest.raises(AppError) as error:
        await call(*args)
    return error.value.code


async def test_tracks_the_given_order_or_the_latest(session, make_user):
    user = await make_user()
    assert await refusal(track_order, session, user) == "ORDER_NOT_FOUND"
    older = await order_placed(session, user, seconds_ago=100)
    newer = await order_placed(session, user)

    assert (await track_order(session, user, older)).status == "OUT_FOR_DELIVERY"
    latest = await track_order(session, user)
    assert (latest.order_id, latest.status, latest.total) == (newer, "PLACED", 343)
    assert latest.can_cancel


async def test_cancel_works_once(session, make_user):
    user = await make_user()
    order_id = await order_placed(session, user, seconds_ago=30)

    cancelled = await cancel_order(session, user, order_id)

    assert (cancelled.status, cancelled.can_cancel) == ("CANCELLED", False)
    assert (await track_order(session, user, order_id)).status == "CANCELLED"
    assert await refusal(cancel_order, session, user, order_id) == "ALREADY_CANCELLED"


async def test_cancel_is_refused_once_preparing(session, make_user):
    user = await make_user()
    order_id = await order_placed(session, user, seconds_ago=61)

    assert await refusal(cancel_order, session, user, order_id) == "CANCEL_TOO_LATE"
    assert (await track_order(session, user, order_id)).status == "PREPARING"


async def test_other_users_cannot_see_or_cancel_it(session, make_user):
    order_id = await order_placed(session, await make_user())
    stranger = await make_user()

    assert await refusal(track_order, session, stranger, order_id) == "ORDER_NOT_FOUND"
    assert await refusal(cancel_order, session, stranger, order_id) == "ORDER_NOT_FOUND"


async def test_api(make_client):
    client = make_client()
    token = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    assert (await client.get("/api/orders/latest")).status_code == 404
    await client.post("/api/cart/items", json={"dish_id": "D0001"})
    confirmation_id = (await client.post("/api/orders/preview")).json()["confirmation_id"]
    placed = await client.post("/api/orders", json={"confirmation_id": confirmation_id})
    order_id = placed.json()["order_id"]

    assert (await client.get("/api/orders/latest")).json()["order_id"] == order_id
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "PLACED"
    assert (await client.post(f"/api/orders/{order_id}/cancel")).json()["status"] == "CANCELLED"
    again = await client.post(f"/api/orders/{order_id}/cancel")
    assert (again.status_code, again.json()["code"]) == (409, "ALREADY_CANCELLED")
