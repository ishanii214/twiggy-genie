"""Previewing and placing orders. No order exists without a confirmation from a preview."""

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Cart, CartItem, Confirmation, Dish, Order, OrderItem, Restaurant, User
from app.schemas import OrderPreview, Placement, UsualItem, UsualOrder
from app.services.cart import (
    cart_limits,
    check_orderable,
    lock_contents,
    reset_cart,
    show_cart,
)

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


async def usable_confirmation(
    session: AsyncSession, user: User, confirmation_id: str
) -> Confirmation:
    confirmation = await session.scalar(
        select(Confirmation)
        # Matching the user too means someone else's id looks the same as a made-up one.
        .where(Confirmation.id == confirmation_id, Confirmation.user_id == user.id)
        .with_for_update()
    )
    if confirmation is None:
        raise AppError("CONFIRMATION_INVALID", "Unknown confirmation. Preview the order first")
    if confirmation.status == "used":
        order_id = await session.scalar(
            select(Order.id).where(Order.confirmation_id == confirmation.id)
        )
        raise AppError(
            "CONFIRMATION_USED", f"This was already ordered as {order_id}", order_id=order_id
        )
    if confirmation.expires_at <= datetime.now(UTC):
        raise AppError("CONFIRMATION_EXPIRED", "The preview has expired. Preview the order again")
    return confirmation


async def place_order(
    session: AsyncSession,
    user: User,
    confirmation_id: str,
    reconfirmation_id: str | None = None,
    enforce_city: bool = False,
) -> Placement:
    """Turn a confirmed preview into an order.

    Above RECONFIRM_ABOVE this takes two calls. The first creates no order and returns a
    reconfirmation id; the second must send both ids.
    """
    # The cart lock comes first, so two calls at once run one after the other. The
    # second one then finds the confirmation already used.
    cart, restaurant, items = await lock_contents(session, user)
    confirmation = await usable_confirmation(session, user, confirmation_id)

    if not items or cart_fingerprint(user, cart, items) != confirmation.cart_hash:
        raise AppError("CART_CHANGED", "The order changed after the preview. Preview it again")
    # The fingerprint covers what the user agreed to. The restaurant may have closed since.
    for _, dish in items:
        check_orderable(user, cart, restaurant, dish, enforce_city)

    if confirmation.total > RECONFIRM_ABOVE:
        if reconfirmation_id is None:
            return await ask_again(session, confirmation)
        if reconfirmation_id != confirmation.reconfirmation_id:
            raise AppError("RECONFIRMATION_INVALID", "The second confirmation does not match")

    now = datetime.now(UTC)
    order = Order(
        id=f"ORD_{secrets.token_hex(6).upper()}",
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        total=confirmation.total,
        delivery_address=user.address_text,
        eta_minutes=show_cart(user, cart, restaurant, items).eta_minutes,
        placed_at=now,
    )
    session.add(order)
    await session.flush()  # the order must exist before its items refer to it
    session.add_all(
        OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.name,
            unit_price=dish.price,
            quantity=item.quantity,
        )
        for item, dish in items
    )
    confirmation.status = "used"
    confirmation.used_at = now
    await reset_cart(session, cart)
    await session.commit()  # everything above is saved together, or not at all

    return Placement(
        status="placed",
        total=order.total,
        message=f"Order placed with {restaurant.name}",
        order_id=order.id,
        order_status="PLACED",
        eta_minutes=order.eta_minutes,
    )


async def ask_again(session: AsyncSession, confirmation: Confirmation) -> Placement:
    """Issue the second id. Asking repeatedly returns the same one and never orders."""
    if confirmation.reconfirmation_id is None:
        confirmation.reconfirmation_id = f"rcf_{secrets.token_urlsafe(16)}"
        confirmation.status = "awaiting_reconfirmation"
        await session.commit()
    return Placement(
        status="needs_reconfirmation",
        total=confirmation.total,
        message=(
            f"No order was placed. ₹{confirmation.total} is above ₹{RECONFIRM_ABOVE}, "
            "so ask the user to confirm the total once more."
        ),
        reconfirmation_id=confirmation.reconfirmation_id,
        expires_at=confirmation.expires_at,
    )


async def get_usual_orders(
    session: AsyncSession, user: User, limit: int = 3
) -> list[UsualOrder]:
    """Summarize the user's most recent/frequent past orders for preference memory (G2)."""
    orders = (
        await session.scalars(
            select(Order)
            .where(Order.user_id == user.id, Order.cancelled_at.is_(None))
            .order_by(Order.placed_at.desc())
            .limit(20)
        )
    ).all()
    if not orders:
        return []

    order_ids = [o.id for o in orders]
    rest_ids = {o.restaurant_id for o in orders}
    restaurants = {
        r.id: r.name
        for r in (
            await session.scalars(select(Restaurant).where(Restaurant.id.in_(rest_ids)))
        ).all()
    }
    items_by_order: dict[str, list[OrderItem]] = {}
    for item in (
        await session.scalars(select(OrderItem).where(OrderItem.order_id.in_(order_ids)))
    ).all():
        items_by_order.setdefault(item.order_id, []).append(item)

    grouped: dict[str, dict] = {}
    for order in orders:
        entry = grouped.get(order.restaurant_id)
        if entry is None:
            grouped[order.restaurant_id] = {
                "restaurant_id": order.restaurant_id,
                "restaurant_name": restaurants.get(order.restaurant_id, order.restaurant_id),
                "order_count": 1,
                "last_total": order.total,
                "items": [
                    UsualItem(
                        dish_id=it.dish_id,
                        name=it.dish_name,
                        quantity=it.quantity,
                        unit_price=it.unit_price,
                    )
                    for it in items_by_order.get(order.id, [])
                ],
            }
        else:
            entry["order_count"] += 1

    ranked = sorted(grouped.values(), key=lambda e: e["order_count"], reverse=True)[:limit]
    return [UsualOrder(**entry) for entry in ranked]
