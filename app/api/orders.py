from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, Session
from app.schemas import (
    OrderPreview,
    OrderTracking,
    Placement,
    PlaceOrderRequest,
    PreviewRequest,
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


@router.get("/latest")
async def track_latest_order(user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.track_order(session, user)


@router.get("/{order_id}")
async def track_order(order_id: str, user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.track_order(session, user, order_id)


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: str, user: CurrentUser, session: Session) -> OrderTracking:
    return await tracking.cancel_order(session, user, order_id)
