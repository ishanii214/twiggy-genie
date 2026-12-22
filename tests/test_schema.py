from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from app.models import CartItem, Confirmation, Dish, Order, Restaurant, User

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

USER = {
    "kind": "eval",
    "city": "Pune",
    "address_text": "Pune",
    "lat": 18.5,
    "lng": 73.9,
    "diet": "veg",
}
RESTAURANT = {
    "id": "R1",
    "name": "Test Kitchen",
    "city": "Pune",
    "cuisine": "Chinese",
    "description": "Test",
    "lat": 18.5,
    "lng": 73.9,
    "rating": 4.2,
    "open_hours": "10:00-23:00",
    "is_open": True,
    "price_band": 2,
}
DISH = {
    "id": "D1",
    "restaurant_id": "R1",
    "name": "Fried Rice",
    "veg_type": "veg",
    "jain_friendly": False,
    "spice_level": 0,
    "allergens": ["soy"],
    "price": 200,
    "prep_minutes": 15,
    "rating": 4.0,
}
CONFIRMATION = {
    "id": "cnf_1",
    "cart_hash": "0" * 64,
    "total": 200,
    "expires_at": NOW + timedelta(minutes=10),
}


def test_migration_matches_models(migrated_database, alembic_config):
    command.check(alembic_config)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("model", "values", "constraint"),
    [
        (User, USER | {"diet": "vegan"}, "ck_users_diet"),
        (User, USER | {"kind": "registered"}, "ck_users_registered_has_login"),
        (Dish, DISH | {"spice_level": 6}, "ck_dishes_spice_level"),
        (CartItem, {"cart_id": uuid4(), "dish_id": "D1", "quantity": 0}, "ck_cart_items_quantity"),
        (
            Confirmation,
            CONFIRMATION | {"user_id": uuid4(), "status": "awaiting_reconfirmation"},
            "ck_confirmations_awaiting_has_reconfirmation",
        ),
    ],
    ids=["unknown-diet", "no-login", "spice-6", "quantity-0", "no-reconfirmation-id"],
)
async def test_database_rejects_invalid_rows(db, model, values, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        await db.execute(insert(model).values(values))


@pytest.mark.anyio
async def test_dataset_quirks_are_accepted(db):
    await db.execute(insert(Restaurant).values(RESTAURANT))
    # Spice level 0 and repeated names in one restaurant both occur in the dataset.
    await db.execute(insert(Dish).values([DISH, DISH | {"id": "D2", "price": 250}]))

    count = await db.scalar(select(func.count()).where(Dish.name == "Fried Rice"))

    assert count == 2


@pytest.mark.anyio
async def test_one_confirmation_cannot_create_two_orders(db):
    user_id = uuid4()
    await db.execute(insert(User).values(USER | {"id": user_id}))
    await db.execute(insert(Restaurant).values(RESTAURANT))
    await db.execute(insert(Confirmation).values(CONFIRMATION | {"user_id": user_id}))
    order = {
        "id": "ORD_1",
        "user_id": user_id,
        "restaurant_id": "R1",
        "confirmation_id": "cnf_1",
        "total": 200,
        "delivery_address": "Pune",
        "eta_minutes": 30,
        "placed_at": NOW,
    }
    await db.execute(insert(Order).values(order))

    with pytest.raises(IntegrityError, match="uq_orders_confirmation_id"):
        await db.execute(insert(Order).values(order | {"id": "ORD_2"}))
