from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_healthz_works_without_a_database():
    settings = Settings(_env_file=None, database_url=None)

    response = TestClient(create_app(settings)).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
