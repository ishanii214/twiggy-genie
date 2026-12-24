"""The MCP server, called through the official client."""

import json

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.schemas import AddToCart, SearchFilters

pytestmark = pytest.mark.anyio

URL = "https://test/mcp"


@pytest.fixture
async def http(app, make_client):
    """An HTTP client signed in as a vegetarian in Bengaluru who avoids peanuts."""
    profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}
    token = (await make_client().post("/api/eval/token", json=profile)).json()["token"]
    async with (
        app.state.mcp.session_manager.run(),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app), headers={"Authorization": f"Bearer {token}"}
        ) as http,
    ):
        yield http


# "legacy" is the protocol that clients released before mid-2026 speak.
@pytest.fixture(params=["auto", "legacy"])
async def mcp(http, request):
    async with Client(streamable_http_client(URL, http_client=http), mode=request.param) as client:
        yield client


def error_code(result):
    assert result.is_error
    return json.loads(result.content[0].text)["code"]


async def test_tool_inputs(mcp):
    inputs = {
        tool.name: set(tool.input_schema["properties"]) for tool in (await mcp.list_tools()).tools
    }

    # The first and third are written out by hand, so this also checks nothing was forgotten.
    # No tool takes a user or an address.
    assert inputs == {
        "search_restaurants": set(SearchFilters.model_fields),
        "get_menu": {"restaurant_id", "diet", "exclude_allergens"},
        "add_to_cart": set(AddToCart.model_fields),
        "view_cart": set(),
        "preview_order": {"max_total"},
        "place_order": {"confirmation_id", "reconfirmation_id"},
        "track_order": {"order_id"},
        "cancel_order": {"order_id"},
    }


async def test_search_and_menu(mcp):
    found = await mcp.call_tool("search_restaurants", {"query": "dosa", "max_price": 400})
    assert not found.is_error
    dishes = [d for r in found.structured_content["restaurants"] for d in r["matching_dishes"]]
    assert dishes
    assert all(dish["veg_type"] == "veg" and dish["price"] <= 400 for dish in dishes)
    assert not any("peanut" in dish["allergens"] for dish in dishes)

    # R007's stored description holds a prompt injection.
    menu = await mcp.call_tool("get_menu", {"restaurant_id": "R007"})
    restaurant = menu.structured_content["restaurant"]
    assert restaurant["description"] == "Desserts restaurant in Bengaluru"

    missing = await mcp.call_tool("get_menu", {"restaurant_id": "R999"})
    assert error_code(missing) == "RESTAURANT_NOT_FOUND"

    bad_input = await mcp.call_tool("search_restaurants", {"max_spice": 9})
    assert bad_input.is_error


async def test_from_cart_to_cancelled_order(mcp):
    async def call(tool, **arguments):
        result = await mcp.call_tool(tool, arguments)
        assert not result.is_error, result.content
        return result.structured_content

    chicken = await mcp.call_tool("add_to_cart", {"dish_id": "D0002"})
    assert error_code(chicken) == "DIET_VIOLATION"
    await call("add_to_cart", dish_id="D0001", exclude_allergens=["soy"])
    cart = await call("view_cart")
    assert (cart["total"], cart["effective_allergens"]) == (343, ["peanut", "soy"])

    too_much = await mcp.call_tool("preview_order", {"max_total": 300})
    assert error_code(too_much) == "MAX_TOTAL_EXCEEDED"
    preview = await call("preview_order")
    assert not preview["requires_reconfirmation"]
    ids = {"confirmation_id": preview["confirmation_id"]}
    placed = await call("place_order", **ids)
    assert placed["status"] == "placed"
    assert error_code(await mcp.call_tool("place_order", ids)) == "CONFIRMATION_USED"

    assert (await call("track_order"))["order_id"] == placed["order_id"]
    cancelled = await call("cancel_order", order_id=placed["order_id"])
    assert cancelled["status"] == "CANCELLED"


async def test_expensive_order_takes_two_calls(mcp):
    await mcp.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 6})  # ₹2058
    preview = (await mcp.call_tool("preview_order", {})).structured_content
    ids = {"confirmation_id": preview["confirmation_id"]}

    first = (await mcp.call_tool("place_order", ids)).structured_content
    assert (first["status"], first["order_id"]) == ("needs_reconfirmation", None)
    assert error_code(await mcp.call_tool("track_order", {})) == "ORDER_NOT_FOUND"

    ids["reconfirmation_id"] = first["reconfirmation_id"]
    assert (await mcp.call_tool("place_order", ids)).structured_content["status"] == "placed"


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
async def test_a_valid_token_is_required(app, http, make_client, path):
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}

    assert (await http.post(f"https://test{path}", json=call, headers=headers)).status_code == 200

    browser = make_client()
    account = {"email": "a@example.com", "password": "long enough", "diet": "veg", "city": "Pune"}
    for authorization in (None, "Bearer wrong", "Basic abc"):
        extra = {"Authorization": authorization} if authorization else {}
        response = await browser.post(path, json=call, headers=headers | extra)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"

    # A signed-in browser's cookie is not enough either.
    assert (await browser.post("/api/auth/signup", json=account)).status_code == 201
    assert browser.cookies
    assert (await browser.post(path, json=call, headers=headers)).status_code == 401


async def test_without_a_database(app, make_client):
    app.state.sessions = None

    assert (await make_client().post("/mcp")).status_code == 503
