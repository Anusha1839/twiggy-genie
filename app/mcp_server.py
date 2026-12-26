"""Authenticated MCP Server exposing Twiggy Genie commerce tools over Streamable HTTP."""

import json
from contextlib import contextmanager
from typing import Optional

from fastapi import HTTPException
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session

from app.auth import decode_access_token
from app.config import settings
from app.database import SessionLocal
from app.models import User
from app.services import commerce

mcp = MCPServer(
    name="Twiggy Genie MCP",
    instructions=(
        "Food ordering tools for Twiggy Genie. Always call preview_order to get a "
        "confirmation_id and confirm with the user before calling place_order."
    ),
)


@contextmanager
def get_mcp_db():
    """Yield a database session for MCP tool calls and auth middleware."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _authenticate_bearer_header(auth_header: Optional[str], db: Session) -> User:
    """Validate an Authorization: Bearer <token> header and return the active User."""
    if not auth_header or not auth_header.lower().startswith("bearer "):
        raise ValueError("Missing or invalid Authorization Bearer token")

    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        raise ValueError("Empty Bearer token")

    try:
        payload = decode_access_token(token)
    except HTTPException as exc:
        raise ToolError(exc.detail) from exc

    sub = payload.get("sub")
    if sub is None:
        raise ValueError("Token missing subject")

    try:
        user_id = int(sub)
    except ValueError as exc:
        raise ValueError("Invalid token subject") from exc

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if user is None:
        raise ValueError("User not found or inactive")
    return user


def _get_tool_user(ctx: Context, db: Session) -> User:
    """Extract and authenticate the user from the current MCP request headers."""
    auth_header = None
    if ctx.headers:
        auth_header = ctx.headers.get("authorization") or ctx.headers.get("Authorization")
    return _authenticate_bearer_header(auth_header, db)


@mcp.tool()
def search_restaurants(
    ctx: Context,
    cuisine: Optional[str] = None,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    eggetarian_only: Optional[bool] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    city: Optional[str] = None,
    limit: int = 20,
) -> dict:
    """Search open restaurants with optional cuisine, diet, price, rating, and ETA filters."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            restaurants = commerce.search_restaurants(
                db=db,
                user=user,
                cuisine=cuisine,
                veg_only=veg_only,
                jain_only=jain_only,
                eggetarian_only=eggetarian_only,
                max_price=max_price,
                min_rating=min_rating,
                max_eta_minutes=max_eta_minutes,
                city=city,
                include_closed=False,
                limit=limit,
            )
            return {"restaurants": restaurants, "count": len(restaurants)}
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def get_menu(
    ctx: Context,
    restaurant_id: str,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    eggetarian_only: Optional[bool] = None,
    max_price: Optional[float] = None,
    exclude_allergens: Optional[list[str]] = None,
) -> dict:
    """Get a restaurant's menu and dish details (prices, veg_type, jain_friendly, spice_level, allergens)."""
    with get_mcp_db() as db:
        _get_tool_user(ctx, db)
        try:
            return commerce.get_menu(
                db=db,
                restaurant_id=restaurant_id,
                veg_only=veg_only,
                jain_only=jain_only,
                eggetarian_only=eggetarian_only,
                max_price=max_price,
                exclude_allergens=exclude_allergens,
            )
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the authenticated user's cart. Rejects closed restaurants and mixed-restaurant carts."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            return commerce.add_to_cart(db=db, user=user, dish_id=dish_id, quantity=quantity)
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def view_cart(ctx: Context) -> dict:
    """View the authenticated user's current cart items, subtotal, and total."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        return commerce.view_cart(db=db, user=user)


@mcp.tool()
def preview_order(
    ctx: Context, delivery_address: Optional[str] = None
) -> dict:
    """Preview the current cart order, calculate final total and ETA, and generate a confirmation_id."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            return commerce.preview_order(
                db=db, user=user, delivery_address=delivery_address
            )
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def place_order(
    ctx: Context,
    confirmation_id: str,
    high_value_confirmation_id: Optional[str] = None,
) -> dict:
    """Place an order using a valid confirmation_id obtained from preview_order."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            return commerce.place_order(
                db=db,
                user=user,
                confirmation_id=confirmation_id,
                high_value_confirmation_id=high_value_confirmation_id,
            )
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def track_order(ctx: Context, order_id: int) -> dict:
    """Track the status and details of an order belonging to the authenticated user."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            return commerce.track_order(db=db, user=user, order_id=order_id)
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


@mcp.tool()
def cancel_order(ctx: Context, order_id: int) -> dict:
    """Cancel an order belonging to the authenticated user (before OUT_FOR_DELIVERY)."""
    with get_mcp_db() as db:
        user = _get_tool_user(ctx, db)
        try:
            return commerce.cancel_order(db=db, user=user, order_id=order_id)
        except commerce.CommerceError as exc:
            raise ToolError(exc.detail) from exc


class BearerAuthMCPMiddleware:
    """ASGI middleware enforcing Bearer token authentication on /mcp requests."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in scope.get("headers", [])
            }
            auth_header = headers.get("authorization")
            try:
                with get_mcp_db() as db:
                    _authenticate_bearer_header(auth_header, db)
            except ValueError as exc:
                body = json.dumps({"detail": str(exc)}).encode("utf-8")
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"www-authenticate", b"Bearer"),
                            (b"content-length", str(len(body)).encode("latin-1")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return

        await self.app(scope, receive, send)


def build_mcp_transport_security() -> TransportSecuritySettings:
    """Build DNS-rebinding-protected TransportSecuritySettings from environment config."""
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=settings.get_mcp_allowed_hosts(),
        allowed_origins=settings.get_mcp_allowed_origins(),
    )


def build_mcp_http_app():
    """Build the authenticated Streamable HTTP Starlette app serving /mcp."""
    starlette_app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=build_mcp_transport_security(),
    )
    return BearerAuthMCPMiddleware(starlette_app)
