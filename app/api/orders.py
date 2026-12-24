from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, Session
from app.schemas import OrderPreview, Placement, PlaceOrderRequest, PreviewRequest
from app.services import orders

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
