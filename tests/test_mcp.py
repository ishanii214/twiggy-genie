"""The MCP server, called through the official client."""

import json

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.schemas import SearchFilters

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


async def test_tools(mcp):
    tools = {tool.name: tool for tool in (await mcp.list_tools()).tools}

    assert set(tools) == {"search_restaurants", "get_menu"}
    # The tool repeats the REST filters by hand, so check that none is forgotten.
    search_inputs = tools["search_restaurants"].input_schema["properties"]
    assert set(search_inputs) == set(SearchFilters.model_fields)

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
    assert missing.is_error
    assert json.loads(missing.content[0].text)["code"] == "RESTAURANT_NOT_FOUND"

    bad_input = await mcp.call_tool("search_restaurants", {"max_spice": 9})
    assert bad_input.is_error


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
