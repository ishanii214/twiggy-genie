"""Two requests at the same moment. These need separate connections and real commits."""

import asyncio

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Order, User
from app.profile import Profile
from app.schemas import AddToCart
from app.services.cart import add_to_cart, view_cart
from app.services.orders import place_order, preview_order

pytestmark = pytest.mark.anyio

DOSA = AddToCart(dish_id="D0001")


@pytest.fixture
async def run(engine):
    """Run a service call as the same user, each time in its own session."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        profile = Profile(city="Bengaluru", diet="veg")
        user = User(kind="eval", **profile.user_columns())
        session.add(user)
        await session.commit()

    async def call(service, *args):
        async with AsyncSession(engine, expire_on_commit=False) as session:
            return await service(session, await session.get(User, user.id), *args)

    yield call

    async with engine.begin() as connection:
        await connection.execute(delete(Order).where(Order.user_id == user.id))
        await connection.execute(delete(User).where(User.id == user.id))


async def test_simultaneous_adds_are_both_kept(run):
    await asyncio.gather(run(add_to_cart, DOSA), run(add_to_cart, DOSA))

    assert (await run(view_cart)).items[0].quantity == 2


async def test_double_click_places_one_order(run, engine):
    await run(add_to_cart, DOSA)
    confirmation_id = (await run(preview_order)).confirmation_id

    results = await asyncio.gather(
        *(run(place_order, confirmation_id) for _ in range(3)), return_exceptions=True
    )

    placed = [result for result in results if not isinstance(result, Exception)]
    refused = [result.code for result in results if isinstance(result, AppError)]
    assert len(placed) == 1
    assert refused == ["CONFIRMATION_USED", "CONFIRMATION_USED"]
    async with engine.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(Order)) == 1
