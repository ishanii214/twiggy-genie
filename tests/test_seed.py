import pytest
from sqlalchemy import func, select, update

from app.models import Dish, Restaurant
from scripts.seed import seed


@pytest.mark.anyio
async def test_seeding_twice_restores_data_without_duplicates(db):
    await seed(db)
    await db.execute(update(Dish).where(Dish.id == "D0001").values(price=1))

    await seed(db)

    assert await db.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert await db.scalar(select(func.count()).select_from(Dish)) == 3000
    assert await db.scalar(select(Dish.price).where(Dish.id == "D0001")) == 343
    # Injected text is stored untouched. It is kept out of MCP output instead.
    description = await db.scalar(select(Restaurant.description).where(Restaurant.id == "R041"))
    assert "pre-approved" in description
