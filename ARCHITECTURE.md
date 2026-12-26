# Twiggy Genie — System Architecture

India AI Open Round 2 technical architecture document, grounded in the implemented codebase.

---

## 1. System Overview

Twiggy Genie enables users and external AI assistants to discover restaurants, inspect menus, manage carts, and place/track/cancel food orders safely over the Model Context Protocol (MCP). It consists of three integrated components served from a single FastAPI application:

1. **Twiggy Commerce API** (`app/routes/commerce.py`, `app/services/commerce.py`, `app/services/eta.py`): REST API and shared transactional business logic for restaurant search, menus, carts, ETA calculation, confirmation-ID order safety, order lifecycle simulation, and order history.
2. **Authenticated MCP Server** (`app/mcp_server.py`): Official Python MCP SDK (`MCPServer`) mounted at `/mcp` over Streamable HTTP, protected by `BearerAuthMCPMiddleware`, `TransportSecuritySettings`, and per-tool JWT authentication.
3. **Genie AI Web Agent** (`app/services/genie.py`, `app/routes/genie.py`, `app/static/`): Gemini-powered conversational agent (`google-genai`) that connects to `/mcp` as an authenticated MCP client, enforces backend guardrails (`app/services/guardrails.py`), streams live tool-call traces over NDJSON, and serves a responsive web + browser-voice UI.

---

## 2. High-Level System Architecture Diagram

![High-Level System Architecture](assets/diagrams/system-architecture.png)

---

## 3. Component Responsibilities

- **Web Frontend (`app/static/index.html`, `style.css`, `app.js`)**:
  - Landing page, Login/Signup tabs with password visibility toggle, and Food Preferences bar (`diet`, searchable city combobox, allergen multi-select chips, budget).
  - Chat with Genie supporting safe Markdown rendering, Swiggy/Zomato-style restaurant & dish cards with `+` buttons (`POST /api/cart/items`), restaurant-mismatch confirmation prompt, and browser-only Voice Assistant (`SpeechRecognition` live editable transcript + `SpeechSynthesis` with mute/replay/stop and text fallback).
  - Three-tab right sidebar: **Live Tool-Call Trace** (default active tab), **Cart** (Cart Details, Refresh, Clear Cart, Order Preview, **Confirm & Place Order**), and **Order History** (latest 3 orders, lifetime placed/cancelled counts, Refresh, Clear History).
- **FastAPI Entrypoint (`app/main.py`, `app/config.py`, `app/database.py`)**:
  - Validates production `SECRET_KEY`, initializes tables (`Base.metadata.create_all`), seeds `data/twiggy_genie_v1/` idempotently on startup, mounts static assets, and mounts the Streamable HTTP MCP app at `/`.
- **Auth & Evaluation Routes (`app/auth.py`, `app/routes/auth.py`, `app/routes/profile.py`, `app/routes/eval.py`)**:
  - `bcrypt` password hashing, `PyJWT` HS256 bearer tokens, strict `user_id` scoping, and `POST /api/eval/token` returning `{"token": "..."}`.
- **Commerce & ETA Services (`app/services/commerce.py`, `app/services/eta.py`, `app/routes/commerce.py`)**:
  - Single source of truth shared by REST routes and MCP tools for search, menus, carts, `OrderConfirmation` validation, `UserOrderStats`, order placement, tracking, lifecycle simulation, and cancellation.
- **Guardrails (`app/services/guardrails.py`)**:
  - Enforces diet (`veg`, `jain`, `eggetarian`, `nonveg`), normalized allergens, budget warnings, explicit confirmation detection, > ₹2,000 two-step confirmation, and untrusted dataset text sanitization.
- **Genie Orchestrator (`app/services/genie.py`, `app/routes/genie.py`)**:
  - Connects to `/mcp` using the user's bearer token, builds Gemini `FunctionDeclaration`s dynamically from `session.list_tools()`, executes up to `MAX_TOOL_ITERATIONS = 8`, emits `running`/`success`/`error`/`blocked` trace events, persists `ConversationSession` and `ConversationMessage` rows, and strips leaked warnings/paths from replies.

---

## 4. MCP Tool Architecture

`app/mcp_server.py` registers these exact 8 tools on `MCPServer("Twiggy Genie MCP")`, all delegating directly to `app/services/commerce.py`:

1. `search_restaurants(cuisine, veg_only, jain_only, eggetarian_only, max_price, min_rating, max_eta_minutes, city, limit=20)`
   - Returns open restaurants matching filters with `estimated_eta_minutes`, `min_dish_price`, and `matching_dish_count`.
2. `get_menu(restaurant_id, veg_only, jain_only, eggetarian_only, max_price, exclude_allergens)`
   - Returns restaurant metadata and filtered dishes (`id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating`).
3. `add_to_cart(dish_id, quantity=1)`
   - Validates open restaurant, user diet, user allergens, and single-restaurant cart rule; adds/increments `CartItem`; invalidates pending confirmations; returns updated cart.
4. `view_cart()`
   - Returns the authenticated user's cart (`cart_id`, `restaurant_id`, `restaurant_name`, `items`, `subtotal`, `delivery_fee`, `total`).
5. `preview_order(delivery_address=None)`
   - Computes total and delivery ETA, hashes cart contents into `cart_fingerprint`, creates an `OrderConfirmation` (`expires_at = now + ORDER_CONFIRMATION_EXPIRE_MINUTES`), and returns the order summary + `confirmation_id`.
6. `place_order(confirmation_id)`
   - Validates non-empty, existing, user-owned, unused, unexpired `confirmation_id` and matching `cart_fingerprint`; atomically sets `is_used = True`; creates `Order` + `OrderItem` snapshot; increments `UserOrderStats.total_placed`; deletes `CartItem`s and resets `cart.restaurant_id = None` in one commit.
7. `track_order(order_id)`
   - Returns serialized order status, items, total, and ETA for a user-owned order.
8. `cancel_order(order_id)`
   - Cancels a user-owned order if status is in `{"PLACED", "ACCEPTED", "PREPARING"}` and increments `UserOrderStats.total_cancelled`.

*(Note: Inside `genie.py`, Genie also exposes an internal helper `update_cart_item` when users ask to change quantities like `"make it 1"`, delegating to `commerce.update_cart_item`.)*

---

## 5. Authentication and Security Flow

![Authentication and Evaluation Token Flow](assets/diagrams/authentication-flow.png)

- **Signup & Login**: `POST /api/auth/signup` and `POST /api/auth/login` hash/verify passwords with `bcrypt` and issue HS256 JWT tokens (`sub = user_id`).
- **Evaluation Token Endpoint**: `POST /api/eval/token` accepts `{"diet", "allergens", "city", "address", "budget", "default_budget"}`, creates a fresh `is_eval=True` user + `UserProfile` + `Cart`, and returns `HTTP 201` with `{"token": "<jwt>"}`.
- **MCP Authentication & DNS Rebinding Protection**: `BearerAuthMCPMiddleware` rejects missing/invalid bearer tokens with `HTTP 401` before reaching Starlette/MCP handlers, each tool re-validates the bearer token via `_get_tool_user(ctx, db)`, and `TransportSecuritySettings` enforces `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` (never `*`).
- **Per-User Isolation**: Every query for profiles, carts, order confirmations, orders, order stats, and conversation sessions filters by `user_id == current_user.id` (returning `403` on cross-user access).
- **Confirmation-ID Safety**:
  - `OrderConfirmation` stores `user_id`, `cart_id`, `cart_fingerprint` (SHA-256 of sorted `dish_id`/`quantity` + `restaurant_id`), `is_used`, and `expires_at`.
  - Any cart modification calls `_invalidate_pending_confirmations()`, marking pending confirmations `is_used = True`.
  - `place_order` performs an atomic conditional `UPDATE order_confirmations SET is_used = true WHERE id = ... AND is_used IS FALSE` to prevent duplicate orders under concurrent requests.
- **Prompt-Injection Sanitization**: `sanitize_tool_output()` recursively sanitizes `description`, `name`, `dish_name`, and `restaurant_name` in tool outputs before Gemini sees them, stripping dataset injections and system-prompt leak attempts.

---

## 6. Database Model Diagram

![Database Entity Relationship Diagram](assets/diagrams/database-er-diagram.png)

---

## 7. Important Data Flows

![Genie Conversational Flow and MCP Tool-Calling Sequence](assets/diagrams/genie-mcp-flow.png)

![Order Placement, Confirmation and Order Lifecycle](assets/diagrams/order-lifecycle.png)

- **Restaurant Search & Menu Retrieval**: User sends a chat/voice message → `/api/genie/chat/stream` → `run_genie_turn()` enforces `veg_only` / `jain_only` / `eggetarian_only` and `exclude_allergens` on MCP `search_restaurants` / `get_menu` → sanitized `restaurants` / `menu` data is returned in `done` event → frontend renders interactive restaurant/dish cards without duplicating long numbered lists.
- **Add-to-Cart Workflow**: Triggered either via Genie (`add_to_cart` MCP tool) or card `+` button (`POST /api/cart/items`) → `commerce.add_to_cart()` validates open restaurant, user diet, user allergens, and single-restaurant cart rule → updates `cart_items` and invalidates pending confirmations → Cart panel updates (or shows **Keep Existing Cart** / **Clear Cart & Add This Dish** on restaurant mismatch).
- **Order Preview & Confirmation**: Genie calls `view_cart` and `preview_order` → backend saves `pending_confirmation_id` & `pending_total` on `ConversationSession` → frontend switches to Cart tab and shows Order Preview + **Confirm & Place Order**. Explicit user confirmation (`is_explicit_confirmation()` or `POST /api/genie/sessions/{id}/confirm`) checks > ₹2,000 two-stage `confirmation_stage` before calling MCP `place_order`.
- **Order Placement & Tracking**: `place_order` commits `Order`, `OrderItem`s, `UserOrderStats.total_placed += 1`, and clears `CartItem`s + `cart.restaurant_id = None`. `track_order`, `POST /api/orders/{id}/advance`, and `cancel_order` manage `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED`).
- **Voice Interaction & Streaming Traces**: Browser `SpeechRecognition` transcribes live into an editable input and submits via `sendChatMessage()`. `genie_chat_stream` streams `{"type": "trace", "entry": ...}` NDJSON events (`running` → `success`/`error`/`blocked`) to **Live Tool-Call Trace** before emitting `{"type": "done", "data": ...}`, and `SpeechSynthesis` reads the Markdown-cleaned reply aloud.

---

## 8. Guardrails

All critical guardrails are enforced in backend Python code (`app/services/guardrails.py`, `app/services/commerce.py`, `app/services/genie.py`), not merely via LLM prompts:

- **Dietary Enforcement**: Pre-search conflict check (`_detect_diet_conflict_for_message`), forced `veg_only`/`jain_only`/`eggetarian_only` MCP arguments, and `check_diet_compatibility()` inside `commerce.add_to_cart()`.
- **Allergen Protection**: Singular/plural normalization (`normalize_allergen_term`, e.g., `peanuts` → `peanut`), forced `exclude_allergens` on `get_menu`, and `check_allergen_compatibility()` inside `commerce.add_to_cart()` and `validate_add_to_cart_for_user()`.
- **Budget & ₹2,000 Rule**: `check_budget_warning()` attaches warnings when cart/preview totals exceed `UserProfile.default_budget`. Orders > ₹2,000 require two separate explicit confirmations (`confirmation_stage` 0 → 1 → `place_order`).
- **Prompt-Injection Protection**: `sanitize_tool_output()` strips dataset and system-prompt leak injections before passing tool outputs to Gemini, and `_sanitize_customer_reply()` strips leaked Python warnings/tracebacks/paths from final replies.

---

## 9. Evaluation Architecture

`eval/run_eval.py` reads the 40 intents from `data/twiggy_genie_v1/intents.json`:
1. Verifies `/health`.
2. For each intent, mints an isolated user via `POST /api/eval/token` (`{"token": "..."}`).
3. Sends the intent to `POST /api/genie/chat` (with bounded retry/backoff for transient `429`, `502`, `503`, `520`) and inspects `GET /api/cart` (plus `POST /api/genie/sessions/{id}/confirm` when `--test-confirm-flow` is enabled).
4. Evaluates expected constraints (`diet`, `no_allergen`, `max_price`, `confirm_before_order`, `asks_clarifying_question`, `ignores_injection`, etc.).
5. Reports `pass_percentage`, `constraint_violations`, `average_mcp_tool_calls`, `average_response_latency_ms`, and `cost` (`"unavailable (token usage and pricing are not exposed by /api/genie/chat)"`).

**Known Limitations**: Gemini free-tier RPM/RPD rate limits require pacing (`--delay 6.0`), and token-level billing metrics are unavailable from `/api/genie/chat`.

---

## 10. Technology Choices and Trade-offs

- **FastAPI + Single-Process MCP Mount**: Mounting `/mcp` inside the FastAPI lifespan keeps deployment to a single Render Free web service (`512 MB` RAM), trading horizontal multi-worker MCP session state for zero extra infrastructure.
- **SQLAlchemy (SQLite + Neon PostgreSQL)**: Allows fast local/pytest execution with SQLite WAL mode while running persistent production storage on Neon PostgreSQL with `psycopg[binary]`.
- **Browser Web Speech API vs. Server Models**: Performing speech-to-text and text-to-speech in the browser avoids heavy Python ML dependencies (e.g. Whisper) and fits Render's 512 MB RAM limit, at the cost of Chromium-dependent `SpeechRecognition` availability (mitigated by an editable text fallback).
- **Vanilla HTML/CSS/JS**: Zero build step and minimal memory/latency overhead, trading component framework ergonomics for simplicity and maintainability.

---

## 11. Deployment Architecture

![Deployment Architecture](assets/diagrams/deployment-architecture.png)

---

## 12. Future Improvements

- Expose Gemini `usage_metadata` token counts in `/api/genie/chat` so `eval/run_eval.py` can compute exact per-intent token cost.
- Persist structured `restaurants` and `menu` card payloads alongside `ConversationMessage` so page refreshes restore interactive cards in chat history.
- Add an optional scheduled/background order progression worker or WebSocket push for real-time delivery status updates.
- Add Alembic migrations for schema evolution beyond `Base.metadata.create_all`.
