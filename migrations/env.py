import asyncio

from alembic import context

from app.config import get_settings
from app.db import make_engine
from app.models import Base


def database_url() -> str:
    # Tests pass their own URL so they can never migrate the production database.
    override = context.config.attributes.get("database_url")
    if override:
        return override
    configured = get_settings().database_url
    if configured is None:
        raise RuntimeError("DATABASE_URL is not set")
    return configured.get_secret_value()


def run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    engine = make_engine(database_url())
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await engine.dispose()


asyncio.run(main())
