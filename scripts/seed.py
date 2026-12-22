"""Load the restaurants and dishes in data/ into Postgres. Safe to run again."""

import asyncio
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import get_settings
from app.db import make_engine
from app.models import Dish, Restaurant

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

Allergen = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]


class Row(BaseModel):
    # strict: "300" is not a price. forbid: an unexpected field is an error.
    model_config = ConfigDict(strict=True, extra="forbid")


class RestaurantRow(Row):
    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float = Field(ge=0, le=5)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishRow(Row):
    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)  # data/README.md says 1-5, but the data uses 0
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


def validate(raw_restaurants: list[dict], raw_dishes: list[dict]) -> tuple[list[dict], list[dict]]:
    """Check every row before anything is written, so bad data never half-loads."""
    restaurants = [RestaurantRow(**row).model_dump() for row in raw_restaurants]
    dishes = [DishRow(**row).model_dump() for row in raw_dishes]

    for rows in (restaurants, dishes):
        ids = [row["id"] for row in rows]
        if len(ids) != len(set(ids)):
            raise ValueError("Dataset contains a repeated id")

    restaurant_ids = {row["id"] for row in restaurants}
    for dish in dishes:
        if dish["restaurant_id"] not in restaurant_ids:
            raise ValueError(f"{dish['id']} belongs to an unknown restaurant")

    return restaurants, dishes


def load_dataset() -> tuple[list[dict], list[dict]]:
    raw_restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    raw_dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    return validate(raw_restaurants, raw_dishes)


async def upsert(connection: AsyncConnection, model, rows: list[dict]) -> None:
    """Insert new rows, and update the ones whose id already exists."""
    statement = insert(model)
    changes = {name: statement.excluded[name] for name in rows[0] if name != "id"}
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["id"], set_=changes), rows
    )


async def seed(connection: AsyncConnection) -> tuple[int, int]:
    restaurants, dishes = load_dataset()
    await upsert(connection, Restaurant, restaurants)  # first, because dishes refer to them
    await upsert(connection, Dish, dishes)
    return len(restaurants), len(dishes)


async def main() -> None:
    database_url = get_settings().database_url
    if database_url is None:
        raise SystemExit("DATABASE_URL is not set")

    engine = make_engine(database_url.get_secret_value())
    async with engine.begin() as connection:  # one transaction: everything loads or nothing does
        restaurant_count, dish_count = await seed(connection)
    await engine.dispose()
    print(f"Loaded {restaurant_count} restaurants and {dish_count} dishes")


if __name__ == "__main__":
    asyncio.run(main())
