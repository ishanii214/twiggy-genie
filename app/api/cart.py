from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, Session
from app.schemas import AddToCart, CartChange, CartOut
from app.services import cart

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def read_cart(user: CurrentUser, session: Session) -> CartOut:
    return await cart.view_cart(session, user)


@router.post("/items")
async def change_cart(
    body: AddToCart, request: Request, user: CurrentUser, session: Session
) -> CartChange:
    enforce_city = request.app.state.settings.enforce_city_boundary
    return await cart.add_to_cart(session, user, body, enforce_city)


@router.delete("")
async def empty_cart(user: CurrentUser, session: Session) -> CartOut:
    return await cart.clear_cart(session, user)
