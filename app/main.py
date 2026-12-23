from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import auth, health
from app.config import Settings, get_settings
from app.db import make_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if app.state.engine:
        await app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    app.state.settings = settings
    # This opens no connection yet; the first query does.
    app.state.engine = (
        make_engine(settings.database_url.get_secret_value()) if settings.database_url else None
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    return app


app = create_app()
