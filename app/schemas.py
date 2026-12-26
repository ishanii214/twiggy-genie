"""The shapes the API accepts and returns. REST and MCP share them."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.guardrails import Diet


class DishOut(BaseModel):
    dish_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    description: str  # written by us, never the dataset's text
    rating: float
    price_band: int
    open_hours: str
    is_open: bool
    travel_minutes: int


class Restrictions(BaseModel):
    """Extra limits for one request. They can tighten the profile, never relax it."""

    diet: Diet | None = None
    exclude_allergens: list[str] = Field(default=[], max_length=20)


class SearchFilters(Restrictions):
    query: str | None = Field(default=None, max_length=100)
    cuisine: str | None = Field(default=None, max_length=50)
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, gt=0)
    sort_by: Literal["relevance", "rating", "price", "eta"] = "relevance"
    limit: int = Field(default=10, ge=1, le=20)
    offset: int = Field(default=0, ge=0)


class RestaurantMatch(RestaurantOut):
    matching_dishes: list[DishOut]


class SearchResult(BaseModel):
    restaurants: list[RestaurantMatch]
    total_matches: int
    no_match_reason: str | None = None


class Menu(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    hidden_by_diet: int
    hidden_by_allergen: int


class AddToCart(Restrictions):
    dish_id: str
    quantity: int = 1
    # "add" increases the quantity. "set" replaces it, and 0 removes the dish.
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLine] = []
    total: int = 0
    eta_minutes: int | None = None
    effective_diet: Diet
    effective_allergens: list[str]
    warnings: list[str] = []


class CartChange(BaseModel):
    cart: CartOut
    message: str


class PreviewRequest(BaseModel):
    # A limit the user stated for this order, such as "under 300".
    max_total: int | None = Field(default=None, gt=0)


class OrderPreview(BaseModel):
    confirmation_id: str
    expires_at: datetime
    cart: CartOut
    delivery_address: str
    over_budget: bool
    default_budget: int
    requires_reconfirmation: bool
    warnings: list[str]


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    reconfirmation_id: str | None = None


class Placement(BaseModel):
    status: Literal["placed", "needs_reconfirmation"]
    total: int
    message: str
    # Filled when the order is placed.
    order_id: str | None = None
    order_status: str | None = None
    eta_minutes: int | None = None
    # Filled when the user must agree a second time.
    reconfirmation_id: str | None = None
    expires_at: datetime | None = None


class TimelineStep(BaseModel):
    status: str
    at: datetime
    reached: bool


class OrderTracking(BaseModel):
    order_id: str
    restaurant_name: str
    status: str
    total: int
    eta_minutes: int
    can_cancel: bool
    timeline: list[TimelineStep]


class UsualItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int


class UsualOrder(BaseModel):
    restaurant_id: str
    restaurant_name: str
    order_count: int
    last_total: int
    items: list[UsualItem]
