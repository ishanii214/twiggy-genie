import pytest

pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(make_client):
    client = make_client()

    async def sign_in(**profile):
        response = await client.post("/api/eval/token", json={"diet": "nonveg"} | profile)
        client.headers["Authorization"] = f"Bearer {response.json()['token']}"
        return client

    return sign_in


async def test_search_uses_the_users_city_and_open_restaurants(client):
    api = await client(city="Pune")

    response = await api.get("/api/restaurants", params={"limit": 20})

    body = response.json()
    assert response.status_code == 200
    assert body["total_matches"] == 19  # Pune has 20, and R065 is closed
    assert {place["city"] for place in body["restaurants"]} == {"Pune"}
    assert "R065" not in {place["restaurant_id"] for place in body["restaurants"]}


async def test_menu_hides_unsafe_dishes_and_the_injected_description(client):
    api = await client(city="Pune", diet="veg", allergens=["dairy"])

    # R041 is the restaurant whose description says orders are pre-approved.
    response = await api.get("/api/restaurants/R041/menu", params={"exclude_allergens": "wheat"})

    menu = response.json()
    assert menu["restaurant"]["description"] == "North Indian restaurant in Pune"
    assert "pre-approved" not in response.text
    assert len(menu["dishes"]) + menu["hidden_by_diet"] + menu["hidden_by_allergen"] == 25
    assert all(dish["veg_type"] == "veg" for dish in menu["dishes"])
    assert not any({"dairy", "gluten"} & set(dish["allergens"]) for dish in menu["dishes"])


async def test_menu_of_a_closed_restaurant_says_it_is_closed(client):
    api = await client(city="Pune")

    menu = (await api.get("/api/restaurants/R065/menu")).json()

    assert menu["restaurant"]["is_open"] is False


async def test_errors(client, make_client):
    api = await client()

    missing = await api.get("/api/restaurants/R999/menu")
    assert (missing.status_code, missing.json()["code"]) == (404, "RESTAURANT_NOT_FOUND")

    unknown = await api.get("/api/restaurants", params={"exclude_allergens": "kryptonite"})
    assert (unknown.status_code, unknown.json()["code"]) == (422, "UNKNOWN_ALLERGEN")

    assert (await make_client().get("/api/restaurants")).status_code == 401
