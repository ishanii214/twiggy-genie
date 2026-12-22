import ssl

from app.db import connection_options

NEON_URL = (
    "postgresql://user:p%40ss@ep-example.neon.tech/neondb"
    "?sslmode=require&channel_binding=require&application_name=twiggy"
)


def test_neon_url_is_converted_for_asyncpg():
    url, connect_args = connection_options(NEON_URL)

    assert url.drivername == "postgresql+asyncpg"
    assert dict(url.query) == {"application_name": "twiggy"}
    assert url.password == "p@ss"
    assert connect_args["ssl"].verify_mode == ssl.CERT_REQUIRED


def test_local_postgres_does_not_use_tls():
    _, connect_args = connection_options("postgresql://user:pass@localhost/twiggy")

    assert connect_args == {}
