import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Report that the process is up. Must never touch the database (Neon quota)."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """Report whether the database answers. For people to check, not for pings."""
    engine = request.app.state.engine
    if engine is None:
        return JSONResponse({"status": "database not configured"}, 503)
    try:
        async with asyncio.timeout(15), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):  # OSError covers refused connections and timeouts
        return JSONResponse({"status": "database unavailable"}, 503)
    return JSONResponse({"status": "ok"})
