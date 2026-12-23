from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models import AuthToken, User

pytestmark = pytest.mark.anyio

ASHA = {
    "email": "Asha@example.com",
    "password": "correct horse",
    "name": "Asha",
    "city": "Pune",
    "diet": "veg",
    "allergens": ["peanuts"],
}
LOGIN = {"email": "asha@example.com", "password": "correct horse"}


async def test_signup_signs_the_user_in_and_stores_only_hashes(make_client, db):
    client = make_client()

    response = await client.post("/api/auth/signup", json=ASHA)

    assert response.status_code == 201
    assert "password" not in response.text
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie

    profile = (await client.get("/api/me")).json()
    assert profile["email"] == "asha@example.com"
    assert profile["allergens"] == ["peanut"]

    assert (await db.scalar(select(User.password_hash))).startswith("$argon2id$")
    assert await db.scalar(select(AuthToken.token_hash)) != client.cookies["session"]


async def test_email_can_only_be_used_once(make_client):
    client = make_client()
    await client.post("/api/auth/signup", json=ASHA)

    response = await client.post("/api/auth/signup", json=ASHA | {"email": "ASHA@EXAMPLE.COM"})

    assert response.status_code == 409


async def test_login_failures_look_the_same(make_client):
    client = make_client()
    await client.post("/api/auth/signup", json=ASHA)

    wrong_password = await client.post("/api/auth/login", json=LOGIN | {"password": "nope"})
    wrong_email = await client.post("/api/auth/login", json=LOGIN | {"email": "no@example.com"})

    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()


async def test_logout_stops_the_token_from_working(make_client):
    client = make_client()
    await client.post("/api/auth/signup", json=ASHA)
    client.cookies.clear()
    assert (await client.post("/api/auth/login", json=LOGIN)).status_code == 200
    token = client.cookies["session"]

    assert (await client.post("/api/auth/logout")).status_code == 204

    # Replaying a copied token must fail too, not just the cleared cookie.
    copied = await make_client().get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert copied.status_code == 401


async def test_expired_and_made_up_tokens_are_rejected(make_client, db):
    client = make_client()
    await client.post("/api/auth/signup", json=ASHA)
    await db.execute(update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))

    assert (await client.get("/api/me")).status_code == 401
    made_up = await make_client().get("/api/me", headers={"Authorization": "Bearer made-up"})
    assert made_up.status_code == 401
    assert (await make_client().get("/api/me")).status_code == 401


async def test_users_only_see_and_change_their_own_profile(make_client):
    asha, ravi = make_client(), make_client()
    await asha.post("/api/auth/signup", json=ASHA)
    await ravi.post("/api/auth/signup", json=ASHA | {"email": "ravi@example.com", "name": "Ravi"})

    updated = await ravi.put("/api/me", json={"city": "Delhi", "diet": "jain", "allergens": []})

    assert updated.status_code == 200
    ravi_profile = (await ravi.get("/api/me")).json()
    asha_profile = (await asha.get("/api/me")).json()
    assert (ravi_profile["city"], ravi_profile["diet"]) == ("Delhi", "jain")
    assert (asha_profile["city"], asha_profile["diet"]) == ("Pune", "veg")


async def test_unknown_allergen_is_refused_at_signup(make_client):
    response = await make_client().post(
        "/api/auth/signup", json=ASHA | {"allergens": ["kryptonite"]}
    )

    assert response.status_code == 422
    assert "Unknown allergen" in response.text
