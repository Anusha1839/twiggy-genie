# Twiggy Genie — Architecture (Stage 2)

## Overview

Stage 2 extends Stage 1 with a shared commerce service layer exposed over both REST (`/api/...`) and an authenticated Streamable HTTP MCP server (`/mcp`):

1. **Shared Commerce Service (`app/services/commerce.py`)**: Single source of truth for restaurant search, menus, cart management, order preview/confirmation, order placement, lifecycle tracking, and cancellation. Both REST routes and MCP tools call these exact functions.
2. **Delivery ETA (`app/services/eta.py`)**: Combines kitchen `prep_minutes` with Haversine distance-based travel time from restaurant `lat`/`lng` to city centroids (when exact user coordinates are not provided), assuming 25 km/h urban delivery speed + 5 min pickup buffer (minimum 10 min travel).
3. **Order Confirmation Safety (`order_confirmations` table)**:
   - `preview_order` computes a SHA-256 `cart_fingerprint` and issues a short-lived `confirmation_id` (`ORDER_CONFIRMATION_EXPIRE_MINUTES`, default 10 min).
   - Any cart mutation (`add_to_cart`, `update_cart_item`, `remove_from_cart`) invalidates pending confirmations.
   - `place_order` validates ownership, expiry, fingerprint match, and uses an atomic conditional `UPDATE ... WHERE is_used = False` to prevent duplicate orders.
4. **Order Lifecycle**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, plus `CANCELLED` (allowed only before `OUT_FOR_DELIVERY`).
5. **Authenticated MCP Server (`app/mcp_server.py`)**: Built with the official `mcp` Python SDK (`MCPServer`, v2.4.0) using Streamable HTTP transport at `/mcp`, protected by `BearerAuthMCPMiddleware` and per-tool user authentication.
