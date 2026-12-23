from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, Session
from app.schemas import Menu, Restrictions, SearchFilters, SearchResult
from app.services import catalog

router = APIRouter(prefix="/api/restaurants", tags=["catalog"])


@router.get("")
async def search_restaurants(
    filters: Annotated[SearchFilters, Query()], user: CurrentUser, session: Session
) -> SearchResult:
    return await catalog.search(session, user, filters)


@router.get("/{restaurant_id}/menu")
async def read_menu(
    restaurant_id: str,
    extra: Annotated[Restrictions, Query()],
    user: CurrentUser,
    session: Session,
) -> Menu:
    return await catalog.get_menu(session, user, restaurant_id, extra)
