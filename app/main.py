from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, cart, catalog, eval, health, orders
from app.config import Settings, get_settings
from app.db import make_engine
from app.errors import HTTP_STATUS, AppError
from app.rate_limit import RateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if app.state.engine:
        await app.state.engine.dispose()


async def show_app_error(request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(
        {"code": error.code, "message": error.message, "details": error.details},
        status_code=HTTP_STATUS.get(error.code, 400),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    app.state.settings = settings
    # This opens no connection yet; the first query does.
    app.state.engine = (
        make_engine(settings.database_url.get_secret_value()) if settings.database_url else None
    )
    app.state.eval_token_limiter = RateLimiter(limit=60, seconds=60)
    app.add_exception_handler(AppError, show_app_error)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(eval.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    return app


app = create_app()
