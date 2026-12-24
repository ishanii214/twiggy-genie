import os

import httpx
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.config import Settings
from app.db import make_engine
from app.main import create_app
from app.models import User
from app.profile import Profile
from database_guard import is_same_database
from scripts.seed import seed


def _setting(name: str) -> str | None:
    return os.environ.get(name) or dotenv_values(".env").get(name)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    test_url = _setting("TEST_DATABASE_URL")
    if not test_url:
        pytest.fail("Set TEST_DATABASE_URL to run the database tests")
    live_url = _setting("DATABASE_URL")
    if live_url and is_same_database(live_url, test_url):
        pytest.fail("TEST_DATABASE_URL points at the live database; refusing to run")
    return test_url


@pytest.fixture(scope="session")
def alembic_config(test_database_url) -> Config:
    config = Config("alembic.ini")
    config.attributes["database_url"] = test_database_url
    return config


@pytest.fixture(scope="session")
def migrated_database(alembic_config, test_database_url) -> str:
    """Rebuild the test database from its migrations, once per test run."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    return test_database_url


@pytest.fixture(scope="session")
async def engine(migrated_database):
    """The rebuilt test database, loaded once with the real dataset."""
    engine = make_engine(migrated_database)
    async with engine.begin() as connection:
        await seed(connection)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db(engine):
    """A connection whose changes are rolled back after each test."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield connection
        await transaction.rollback()


@pytest.fixture
async def session(db):
    """A database session for calling services directly."""
    async with AsyncSession(
        db, expire_on_commit=False, join_transaction_mode="create_savepoint"
    ) as session:
        yield session


@pytest.fixture
async def make_user(session):
    async def make(**profile):
        profile = {"city": "Bengaluru", "diet": "nonveg"} | profile
        user = User(kind="eval", **Profile(**profile).user_columns())
        session.add(user)
        await session.commit()
        return user

    return make


@pytest.fixture
def app(db):
    """The API, using this test's database transaction."""
    app = create_app(Settings(_env_file=None, database_url=None))

    async def get_test_session():
        # commit() inside the app only ends a savepoint, so the test can still roll back.
        async with AsyncSession(
            db, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    return app


@pytest.fixture
async def make_client(app):
    """Build separate API clients, each with its own cookies."""
    clients = []

    def make() -> httpx.AsyncClient:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="https://test"
        )
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()
