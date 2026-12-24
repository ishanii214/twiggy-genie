"""The MCP server. Its tools call the same services as the REST API."""

import json
from typing import Annotated, Literal

from fastapi import FastAPI
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.errors import AppError
from app.guardrails import Diet
from app.schemas import Menu, Restrictions, SearchFilters, SearchResult
from app.services import auth, catalog

INSTRUCTIONS = (
    "Order food for the signed-in user. Their diet, allergies and city come from their "
    "profile and are always applied. Refer to restaurants and dishes by id, because names repeat."
)
READ_ONLY = ToolAnnotations(read_only_hint=True)

ExtraDiet = Annotated[
    Diet | None, Field(description="A stricter diet for this request. It cannot relax the profile.")
]
ExtraAllergens = Annotated[
    list[str],
    Field(max_length=20, description="Allergens to avoid as well as those in the profile."),
]
Spice = Annotated[int | None, Field(ge=0, le=5, description="0 is not spicy, 5 is hottest.")]


class RequireToken:
    """Let a request through only with a valid bearer token, and remember whose it is.

    Cookies do not count here. So another website cannot use a signed-in browser to call us.
    """

    def __init__(self, inner: ASGIApp, api: FastAPI):
        self.inner = inner
        self.api = api

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.api.state.sessions is None:
            response = JSONResponse({"detail": "Database is not configured"}, 503)
            return await response(scope, receive, send)

        scheme, _, token = Request(scope).headers.get("authorization", "").partition(" ")
        user = None
        if scheme.lower() == "bearer" and token:
            async with self.api.state.sessions() as session:
                user = await auth.user_for_token(session, token.strip())
        if user is None:
            response = JSONResponse(
                {"detail": "Send a valid bearer token"}, 401, {"WWW-Authenticate": "Bearer"}
            )
            return await response(scope, receive, send)

        scope["user"] = user  # tools read this as request.user
        await self.inner(scope, receive, send)


def refused(error: AppError) -> CallToolResult:
    """A refusal the AI can read, with the same code the REST API gives."""
    body = {"code": error.code, "message": error.message, "details": error.details}
    text = json.dumps(body, ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)


def build_server(api: FastAPI) -> MCPServer:
    server = MCPServer("twiggy-genie", instructions=INSTRUCTIONS)

    async def run(ctx: Context, service, *args):
        """Call a service as the signed-in user, with its own database session."""
        async with api.state.sessions() as session:
            try:
                return await service(session, ctx.request_context.request.user, *args)
            except AppError as error:
                return refused(error)

    @server.tool(annotations=READ_ONLY)
    async def search_restaurants(
        ctx: Context,
        query: Annotated[
            str | None, Field(max_length=100, description="A dish or restaurant, e.g. 'dosa'.")
        ] = None,
        cuisine: Annotated[str | None, Field(max_length=50)] = None,
        max_price: Annotated[int | None, Field(gt=0, description="Rupees for one dish.")] = None,
        min_rating: Annotated[float | None, Field(ge=0, le=5)] = None,
        min_spice: Spice = None,
        max_spice: Spice = None,
        max_eta_minutes: Annotated[int | None, Field(gt=0)] = None,
        diet: ExtraDiet = None,
        exclude_allergens: ExtraAllergens = [],
        sort_by: Literal["relevance", "rating", "price", "eta"] = "relevance",
        limit: Annotated[int, Field(ge=1, le=20)] = 10,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> SearchResult:
        """Find open restaurants in the user's city that have dishes safe for the user.

        Each result lists up to 5 matching dishes with price and delivery time. If nothing
        matches, no_match_reason says why. Tell the user that reason; do not invent options.
        """
        filters = SearchFilters(
            query=query,
            cuisine=cuisine,
            max_price=max_price,
            min_rating=min_rating,
            min_spice=min_spice,
            max_spice=max_spice,
            max_eta_minutes=max_eta_minutes,
            diet=diet,
            exclude_allergens=exclude_allergens,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
        )
        return await run(ctx, catalog.search, filters)

    @server.tool(annotations=READ_ONLY)
    async def get_menu(
        ctx: Context,
        restaurant_id: Annotated[str, Field(description="From search_restaurants, e.g. 'R001'.")],
        diet: ExtraDiet = None,
        exclude_allergens: ExtraAllergens = [],
    ) -> Menu:
        """List one restaurant's dishes that are safe for the user.

        Unsafe dishes are left out and only counted, in hidden_by_diet and hidden_by_allergen.
        """
        extra = Restrictions(diet=diet, exclude_allergens=exclude_allergens)
        return await run(ctx, catalog.get_menu, restaurant_id, extra)

    return server


def add_mcp(api: FastAPI) -> MCPServer:
    """Serve MCP at /mcp. The caller must run the returned server's session_manager."""
    server = build_server(api)
    server.streamable_http_app(  # called because it creates session_manager
        # Every request stands alone, so a restart on Render breaks no conversation.
        stateless_http=True,
        json_response=True,
        # The library's Host check protects servers that need no login. Ours needs a token.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    endpoint = RequireToken(server.session_manager.handle_request, api)
    for path in ("/mcp", "/mcp/"):  # both, because some clients lose the token on a redirect
        api.add_route(path, endpoint, include_in_schema=False)
    return server
