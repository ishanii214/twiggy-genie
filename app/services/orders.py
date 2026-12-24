"""Order previews. A preview creates the confirmation that placing an order requires."""

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Cart, CartItem, Confirmation, Dish, User
from app.schemas import OrderPreview
from app.services.cart import cart_limits, check_orderable, lock_contents, show_cart

CONFIRMATION_LIFETIME = timedelta(minutes=10)
RECONFIRM_ABOVE = 2000  # rupees


def cart_fingerprint(user: User, cart: Cart, items: list[tuple[CartItem, Dish]]) -> str:
    """A hash of everything the user agreed to.

    It is saved with the confirmation and compared again when the order is placed.
    If anything here changed in between, the two hashes differ.
    """
    diet, avoid = cart_limits(user, cart)
    agreed = {
        "restaurant": cart.restaurant_id,
        "items": sorted([dish.id, item.quantity, dish.price] for item, dish in items),
        "address": user.address_text,
        "diet": diet,
        "allergens": sorted(avoid),
    }
    return hashlib.sha256(json.dumps(agreed, sort_keys=True).encode()).hexdigest()


async def preview_order(
    session: AsyncSession, user: User, max_total: int | None = None, enforce_city: bool = False
) -> OrderPreview:
    """Check the cart, show the final bill and issue a confirmation. Creates no order."""
    cart, restaurant, items = await lock_contents(session, user)
    if not items:
        raise AppError("CART_EMPTY", "The cart is empty, so there is nothing to order")
    for _, dish in items:
        check_orderable(user, cart, restaurant, dish, enforce_city)

    view = show_cart(user, cart, restaurant, items)
    if max_total is not None and view.total > max_total:
        raise AppError(
            "MAX_TOTAL_EXCEEDED",
            f"The total is ₹{view.total}, which is above the ₹{max_total} limit",
            total=view.total,
            max_total=max_total,
        )

    confirmation = Confirmation(
        id=f"cnf_{secrets.token_urlsafe(16)}",
        user_id=user.id,
        cart_hash=cart_fingerprint(user, cart, items),
        total=view.total,
        expires_at=datetime.now(UTC) + CONFIRMATION_LIFETIME,
    )
    session.add(confirmation)
    await session.commit()

    over_budget = view.total > user.default_budget
    warnings = list(view.warnings)
    if over_budget:
        warnings.append(f"₹{view.total} is over the usual budget of ₹{user.default_budget}.")
    return OrderPreview(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        cart=view,
        delivery_address=user.address_text,
        over_budget=over_budget,
        default_budget=user.default_budget,
        requires_reconfirmation=view.total > RECONFIRM_ABOVE,
        warnings=warnings,
    )
