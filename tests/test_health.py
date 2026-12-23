import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_client(database_url=None):
    return TestClient(create_app(Settings(_env_file=None, database_url=database_url)))


def test_healthz_works_without_a_database():
    response = make_client().get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("database_url", "status"),
    [
        (None, "database not configured"),
        # Nothing listens on port 1, so the connection is refused.
        ("postgresql://user:secret@127.0.0.1:1/none", "database unavailable"),
    ],
)
def test_readyz_reports_a_missing_database(database_url, status):
    client = make_client(database_url)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": status}
    assert client.get("/healthz").status_code == 200


@pytest.mark.anyio
async def test_readyz_is_ok_with_a_database(app, engine, make_client):
    app.state.engine = engine

    response = await make_client().get("/readyz")

    assert response.status_code == 200
