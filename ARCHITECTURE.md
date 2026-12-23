# Twiggy Genie — Architecture (Stages 1–3)

## System Layers

1. **Web UI (`app/static/`)**: Responsive HTML/CSS/JS client communicating with `/api/auth/*`, `/api/profile`, `/api/cart`, and `/api/genie/*` using the user's JWT bearer token. Never receives or stores `GEMINI_API_KEY`.
2. **Genie Agent (`app/services/genie.py`)**:
   - Uses the official `google-genai` SDK (`client.aio.models.generate_content`) with dynamic `FunctionDeclaration`s generated from `session.list_tools()` over the authenticated `/mcp` Streamable HTTP endpoint.
   - Persists multi-turn history in `conversation_sessions` and `conversation_messages`, strictly scoped to `user_id`.
3. **Backend Guardrails (`app/services/guardrails.py`)**:
   - **Diet & Allergen Enforcement**: Validates `dish_id` against `UserProfile.diet` (`veg`, `nonveg`, `jain`) and `UserProfile.allergens` before `add_to_cart` executes.
   - **Budget Protection**: Warns when projected cart or preview totals exceed `UserProfile.default_budget`.
   - **Confirmation & ₹2,000 Rule**: `place_order` is blocked in backend code unless the user gives explicit confirmation after `preview_order`; orders exceeding `₹2,000` require an additional explicit confirmation step (`confirmation_stage`).
   - **Prompt-Injection Protection**: Sanitizes untrusted dataset strings (`description`, `name`, `dish_name`, `restaurant_name`) before passing tool results to Gemini.
4. **Authenticated MCP Server (`app/mcp_server.py`)**: Exposes the 8 commerce tools over Streamable HTTP (`/mcp`) protected by `BearerAuthMCPMiddleware` and per-tool JWT checks.
5. **Shared Commerce & Database (`app/services/commerce.py`, `app/models.py`)**: Single source of truth for search, menu, cart, `OrderConfirmation` fingerprinting, and order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, plus `CANCELLED`).
