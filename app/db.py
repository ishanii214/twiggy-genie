import ssl

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def connection_options(database_url: str) -> tuple[URL, dict]:
    """Turn a standard Postgres URL into the form asyncpg expects.

    Neon URLs carry sslmode and channel_binding. Those are libpq options that
    asyncpg does not accept as arguments, so TLS is passed separately.
    """
    url = make_url(database_url).set(drivername="postgresql+asyncpg")
    url = url.difference_update_query(["sslmode", "channel_binding"])
    if url.host in LOCAL_HOSTS:
        return url, {}
    # The default context encrypts the connection and verifies the server's certificate.
    return url, {"ssl": ssl.create_default_context()}


def make_engine(database_url: str) -> AsyncEngine:
    url, connect_args = connection_options(database_url)
    return create_async_engine(
        url,
        connect_args=connect_args,
        pool_size=5,
        pool_pre_ping=True,  # Neon sleeps when idle, which leaves dead connections behind
    )
