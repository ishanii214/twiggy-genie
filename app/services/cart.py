"""One cart per user, holding dishes from one restaurant."""

from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.guardrails import Diet, check_dish, stricter_diet
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.schemas import AddToCart, CartChange, CartLine, CartOut
from app.services.catalog import request_allergens, travel_to

MAX_QUANTITY = 50


def cart_limits(user: User, cart: Cart) -> tuple[Diet, set[str]]:
    """The user's profile combined with everything they ruled out in chat."""
    return (
        stricter_diet(user.diet, cart.extra_diet),
        set(user.allergens) | set(cart.extra_allergens),
    )


def cart_warnings(
    user: User, cart: Cart, restaurant: Restaurant, items: list[tuple[CartItem, Dish]]
) -> list[str]:
    diet, avoid = cart_limits(user, cart)
    warnings = [
        f"{violation.message}. Remove it before ordering."
        for _, dish in items
        for violation in check_dish(dish, diet, avoid)
    ]
    if not restaurant.is_open:
        warnings.append(f"{restaurant.name} is closed and cannot take orders.")
    if restaurant.city != user.city:
        warnings.append(f"{restaurant.name} is in {restaurant.city}, but you are in {user.city}.")
    return warnings


def show_cart(
    user: User, cart: Cart, restaurant: Restaurant | None, items: list[tuple[CartItem, Dish]]
) -> CartOut:
    diet, avoid = cart_limits(user, cart)
    view = CartOut(effective_diet=diet, effective_allergens=sorted(avoid))
    if restaurant and items:
        view.restaurant_id = restaurant.id
        view.restaurant_name = restaurant.name
        view.items = [
            CartLine(
                dish_id=dish.id,
                name=dish.name,
                quantity=item.quantity,
                unit_price=dish.price,
                line_total=dish.price * item.quantity,
            )
            for item, dish in items
        ]
        view.total = sum(line.line_total for line in view.items)
        # The kitchen cooks everything together, so the slowest dish decides.
        view.eta_minutes = max(dish.prep_minutes for _, dish in items) + travel_to(user, restaurant)
        view.warnings = cart_warnings(user, cart, restaurant, items)
    return view


async def load_items(session: AsyncSession, cart: Cart) -> list[tuple[CartItem, Dish]]:
    rows = await session.execute(
        select(CartItem, Dish)
        .join(Dish, Dish.id == CartItem.dish_id)
        .where(CartItem.cart_id == cart.id)
        .order_by(Dish.id)
    )
    return [tuple(row) for row in rows]


async def lock_cart(session: AsyncSession, user: User) -> Cart:
    """Get the user's cart, creating it if needed, and hold it until the next commit.

    The lock makes two changes at once run one after the other, so none is lost.
    """
    await session.execute(
        insert(Cart).values(id=uuid4(), user_id=user.id).on_conflict_do_nothing()
    )
    return await session.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update())


async def lock_contents(
    session: AsyncSession, user: User
) -> tuple[Cart, Restaurant | None, list[tuple[CartItem, Dish]]]:
    cart = await lock_cart(session, user)
    restaurant = await session.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    return cart, restaurant, await load_items(session, cart)


async def view_cart(session: AsyncSession, user: User) -> CartOut:
    cart = await session.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        return show_cart(user, Cart(extra_allergens=[]), None, [])
    restaurant = await session.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    return show_cart(user, cart, restaurant, await load_items(session, cart))


async def reset_cart(session: AsyncSession, cart: Cart) -> None:
    """Remove the dishes and also forget the limits added in chat."""
    await session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    cart.extra_diet = None
    cart.extra_allergens = []


async def clear_cart(session: AsyncSession, user: User) -> CartOut:
    cart = await lock_cart(session, user)
    await reset_cart(session, cart)
    await session.commit()
    return show_cart(user, cart, None, [])


def check_quantity(change: AddToCart) -> None:
    lowest = 0 if change.mode == "set" else 1
    if not lowest <= change.quantity <= MAX_QUANTITY:
        raise AppError(
            "INVALID_QUANTITY",
            f"Quantity must be {lowest} to {MAX_QUANTITY} when mode is '{change.mode}'",
        )


def check_orderable(
    user: User, cart: Cart, restaurant: Restaurant, dish: Dish, enforce_city: bool
) -> None:
    if not restaurant.is_open:
        raise AppError("RESTAURANT_CLOSED", f"{restaurant.name} is closed right now")
    if enforce_city and restaurant.city != user.city:
        raise AppError(
            "OUT_OF_DELIVERY_AREA", f"{restaurant.name} delivers only in {restaurant.city}"
        )
    violations = check_dish(dish, *cart_limits(user, cart))
    if violations:
        raise AppError(violations[0].code, "; ".join(v.message for v in violations))


async def add_to_cart(
    session: AsyncSession, user: User, change: AddToCart, enforce_city: bool = False
) -> CartChange:
    check_quantity(change)
    new_allergens = request_allergens(change)

    row = (
        await session.execute(
            select(Dish, Restaurant)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .where(Dish.id == change.dish_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError("DISH_NOT_FOUND", f"There is no dish '{change.dish_id}'")
    dish, restaurant = row

    cart = await lock_cart(session, user)
    # Limits stated in chat stay with the cart, so they still apply when ordering.
    cart.extra_diet = stricter_diet(cart.extra_diet or user.diet, change.diet)
    cart.extra_allergens = sorted(set(cart.extra_allergens) | new_allergens)

    items = await load_items(session, cart)
    existing = next((item for item, _ in items if item.dish_id == dish.id), None)
    if change.mode == "set" and existing is None:
        raise AppError("NOT_IN_CART", f"{dish.name} is not in the cart, so it cannot be changed")

    if change.quantity == 0:  # removing is always allowed, even if the dish is now unsafe
        await session.delete(existing)
        items = [(item, other) for item, other in items if item is not existing]
        message = f"Removed {dish.name}"
    else:
        check_orderable(user, cart, restaurant, dish, enforce_city)
        if items and cart.restaurant_id != restaurant.id:
            if not change.replace_cart:
                raise AppError(
                    "DIFFERENT_RESTAURANT",
                    "The cart already has dishes from another restaurant. "
                    "Ask the user, then use replace_cart=true to start a new cart.",
                    cart_restaurant_id=cart.restaurant_id,
                )
            await session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
            items = []

        if existing is None:
            existing = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=change.quantity)
            session.add(existing)
            items = sorted([*items, (existing, dish)], key=lambda pair: pair[1].id)
        elif change.mode == "set":
            existing.quantity = change.quantity
        else:
            if existing.quantity + change.quantity > MAX_QUANTITY:
                raise AppError("INVALID_QUANTITY", f"The limit is {MAX_QUANTITY} of one dish")
            existing.quantity += change.quantity
        message = f"{dish.name} is now × {existing.quantity}"

    cart.restaurant_id = restaurant.id if items else None
    await session.commit()
    return CartChange(cart=show_cart(user, cart, restaurant, items), message=message)
