from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import AuthToken, User
from app.rate_limit import RateLimiter

pytestmark = pytest.mark.anyio

# The exact shape from the contest brief.
GRADER_REQUEST = {"diet": "jain", "allergens": ["peanut"], "city": "Mumbai", "budget": 350}


async def test_contract_and_profile(make_client, db):
    client = make_client()

    response = await client.post("/api/eval/token", json=GRADER_REQUEST)

    assert response.status_code == 200
    assert list(response.json()) == ["token"]

    headers = {"Authorization": f"Bearer {response.json()['token']}"}
    profile = (await client.get("/api/me", headers=headers)).json()
    assert profile["diet"] == "jain"
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Mumbai"
    assert profile["default_budget"] == 350

    remaining = await db.scalar(select(AuthToken.expires_at)) - datetime.now(UTC)
    assert timedelta(hours=23) < remaining <= timedelta(hours=24)


async def test_every_call_creates_a_new_user(make_client, db):
    client = make_client()

    first = await client.post("/api/eval/token", json=GRADER_REQUEST)
    second = await client.post("/api/eval/token", json=GRADER_REQUEST)

    assert first.json()["token"] != second.json()["token"]
    assert await db.scalar(select(func.count()).select_from(User)) == 2


async def test_only_diet_is_required(make_client, db):
    response = await make_client().post("/api/eval/token", json={"diet": "nonveg"})

    assert response.status_code == 200
    user = (await db.execute(select(User.city, User.allergens, User.default_budget))).one()
    assert tuple(user) == ("Bengaluru", [], 500)


@pytest.mark.parametrize(
    "change",
    [{"diet": "vegan"}, {"allergens": ["kryptonite"]}, {"city": "Paris"}, {"budget": 0}],
    ids=["diet", "allergen", "city", "budget"],
)
async def test_invalid_input_is_rejected(make_client, change):
    response = await make_client().post("/api/eval/token", json=GRADER_REQUEST | change)

    assert response.status_code == 422


async def test_too_many_calls_are_refused(app, make_client):
    app.state.eval_token_limiter = RateLimiter(limit=1, seconds=60)
    client = make_client()

    assert (await client.post("/api/eval/token", json=GRADER_REQUEST)).status_code == 200
    refused = await client.post("/api/eval/token", json=GRADER_REQUEST)

    assert refused.status_code == 429
    assert refused.headers["retry-after"] == "60"
