"""Following and cancelling orders. Progress is simulated from the time of the order."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Order, Restaurant, User
from app.schemas import OrderTracking, TimelineStep

# Seconds after the order was placed. Real deliveries are slower; this is a demo clock.
STEPS = {
    "PLACED": 0,
    "ACCEPTED": 20,
    "PREPARING": 60,
    "OUT_FOR_DELIVERY": 90,
    "DELIVERED": 120,
}
CANCEL_WINDOW = timedelta(seconds=STEPS["PREPARING"])


def build_timeline(
    placed_at: datetime, cancelled_at: datetime | None, now: datetime
) -> list[TimelineStep]:
    """Every step with its time. A cancelled order stops at the steps it had reached."""
    steps = [(status, placed_at + timedelta(seconds=after)) for status, after in STEPS.items()]
    if cancelled_at:
        steps = [(status, at) for status, at in steps if at <= cancelled_at]
        steps.append(("CANCELLED", cancelled_at))
    return [TimelineStep(status=status, at=at, reached=at <= now) for status, at in steps]


def can_cancel(order: Order, now: datetime) -> bool:
    return order.cancelled_at is None and now < order.placed_at + CANCEL_WINDOW


async def find_order(
    session: AsyncSession, user: User, order_id: str | None, lock: bool = False
) -> Order:
    """The given order, or the latest one. Other people's orders count as not found."""
    query = select(Order).where(Order.user_id == user.id)
    if order_id is not None:
        query = query.where(Order.id == order_id)
    query = query.order_by(Order.placed_at.desc()).limit(1)
    order = await session.scalar(query.with_for_update() if lock else query)
    if order is None:
        message = f"No order {order_id}" if order_id else "There are no orders yet"
        raise AppError("ORDER_NOT_FOUND", message)
    return order


async def describe(session: AsyncSession, order: Order, now: datetime) -> OrderTracking:
    restaurant = await session.get(Restaurant, order.restaurant_id)
    timeline = build_timeline(order.placed_at, order.cancelled_at, now)
    # PLACED always counts, even if this server's clock is slightly behind.
    reached = [step.status for step in timeline if step.reached] or ["PLACED"]
    return OrderTracking(
        order_id=order.id,
        restaurant_name=restaurant.name,
        status=reached[-1],
        total=order.total,
        eta_minutes=order.eta_minutes,
        can_cancel=can_cancel(order, now),
        timeline=timeline,
    )


async def track_order(
    session: AsyncSession, user: User, order_id: str | None = None
) -> OrderTracking:
    return await describe(session, await find_order(session, user, order_id), datetime.now(UTC))


async def cancel_order(session: AsyncSession, user: User, order_id: str) -> OrderTracking:
    # Locked, so of two cancels at once the second one sees the first.
    order = await find_order(session, user, order_id, lock=True)
    now = datetime.now(UTC)
    if order.cancelled_at:
        raise AppError("ALREADY_CANCELLED", f"{order.id} was already cancelled")
    if not can_cancel(order, now):
        raise AppError("CANCEL_TOO_LATE", "The restaurant has started preparing this order")
    order.cancelled_at = now
    await session.commit()
    return await describe(session, order, now)


def snapshot_at(
    *,
    order_id: str,
    restaurant_name: str,
    total: int,
    eta_minutes: int,
    placed_at: datetime,
    cancelled_at: datetime | None,
    now: datetime,
) -> OrderTracking:
    """Compute an OrderTracking snapshot purely from timestamps (no DB query)."""
    timeline = build_timeline(placed_at, cancelled_at, now)
    reached = [step.status for step in timeline if step.reached] or ["PLACED"]
    return OrderTracking(
        order_id=order_id,
        restaurant_name=restaurant_name,
        status=reached[-1],
        total=total,
        eta_minutes=eta_minutes,
        can_cancel=cancelled_at is None and now < placed_at + CANCEL_WINDOW,
        timeline=timeline,
    )


def remaining_milestone_delays(tracking: OrderTracking, now: datetime) -> list[tuple[datetime, float]]:
    """Return future timeline steps with seconds to wait from `now`."""
    if tracking.status in ("DELIVERED", "CANCELLED"):
        return []
    delays: list[tuple[datetime, float]] = []
    for step in tracking.timeline:
        if not step.reached and step.at > now:
            delays.append((step.at, (step.at - now).total_seconds()))
    return delays
