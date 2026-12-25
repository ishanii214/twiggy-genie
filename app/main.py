from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DataError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import auth, cart, catalog, chat, eval, health, orders
from app.config import Settings, get_settings
from app.db import make_engine
from app.errors import HTTP_STATUS, INVALID_INPUT, AppError
from app.genie.llm import build_adapter
from app.mcp_server import add_mcp
from app.rate_limit import RateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with app.state.mcp.session_manager.run():
        yield
    if app.state.engine:
        await app.state.engine.dispose()


async def show_app_error(request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(
        {"code": error.code, "message": error.message, "details": error.details},
        status_code=HTTP_STATUS.get(error.code, 400),
    )


async def show_data_error(request: Request, error: DataError) -> JSONResponse:
    return await show_app_error(request, INVALID_INPUT)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    app.state.settings = settings
    # This opens no connection yet; the first query does.
    app.state.engine = (
        make_engine(settings.database_url.get_secret_value()) if settings.database_url else None
    )
    app.state.sessions = (
        async_sessionmaker(app.state.engine, expire_on_commit=False) if app.state.engine else None
    )
    app.state.eval_token_limiter = RateLimiter(limit=60, seconds=60)
    app.state.llm = build_adapter(settings)
    app.add_exception_handler(AppError, show_app_error)
    app.add_exception_handler(DataError, show_data_error)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(eval.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.state.mcp = add_mcp(app)
    dist_dir = Path("frontend/dist")
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=dist_dir, html=True), name="web")
    return app


app = create_app()
