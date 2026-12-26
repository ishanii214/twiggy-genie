import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, Session
from app.schemas import (
    OrderPreview,
    OrderTracking,
    Placement,
    PlaceOrderRequest,
    PreviewRequest,
    UsualOrder,
)
from app.services import orders, tracking

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
async def preview_order(
    request: Request, user: CurrentUser, session: Session, body: PreviewRequest | None = None
) -> OrderPreview:
    max_total = body.max_total if body else None
    enforce_city = request.app.state.settings.enforce_city_boundary
    return await orders.preview_order(session, user, max_total, enforce_city)


@router.post("")
async def place_order(
    body: PlaceOrderRequest, request: Request, user: CurrentUser, session: Session
) -> Placement:
    enforce_city = request.app.state.settings.enforce_city_boundary
    return await orders.place_order(
        session, user, body.confirmation_id, body.reconfirmation_id, enforce_city
    )


@router.get("/usuals")
async def list_usual_orders(user: CurrentUser, session: Session) -> list[UsualOrder]:
    return await orders.get_usual_orders(session, user)


@router.get("/latest")
async def track_latest_order(user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.track_order(session, user)


@router.get("/{order_id}")
async def track_order(order_id: str, user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.track_order(session, user, order_id)


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: str, user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.cancel_order(session, user, order_id)


@router.get("/{order_id}/events")
async def stream_order_events(
    order_id: str, request: Request, user: CurrentUser, session: Session
) -> StreamingResponse:
    """Stream live status transitions computed from the deterministic timeline.

    Reads the database once on connect; no background polling (Neon quota).
    """
    order = await tracking.find_order(session, user, order_id)
    now = datetime.now(UTC)
    initial = await tracking.describe(session, order, now)
    placed_at = order.placed_at
    cancelled_at = order.cancelled_at
    restaurant_name = initial.restaurant_name
    total = initial.total
    eta_minutes = initial.eta_minutes

    async def events() -> AsyncIterator[str]:
        yield f"event: status\ndata: {initial.model_dump_json()}\n\n"
        for milestone_at, wait_seconds in tracking.remaining_milestone_delays(initial, now):
            if await request.is_disconnected():
                return
            await asyncio.sleep(max(0.0, wait_seconds))
            if await request.is_disconnected():
                return
            update = tracking.snapshot_at(
                order_id=order_id,
                restaurant_name=restaurant_name,
                total=total,
                eta_minutes=eta_minutes,
                placed_at=placed_at,
                cancelled_at=cancelled_at,
                now=milestone_at,
            )
            yield f"event: status\ndata: {update.model_dump_json()}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
