# Twiggy Genie — Architecture

## System Layers

1. **Web UI & Voice Assistant (`app/static/`)**: Responsive HTML/CSS/JS client communicating with `/api/auth/*`, `/api/profile`, `/api/cart`, and `/api/genie/*` using the user's JWT bearer token. Never receives or stores `GEMINI_API_KEY`. Includes a browser-only Voice Assistant (`SpeechRecognition` live editable transcription + `SpeechSynthesis` playback with mute/replay/stop controls and text fallback) with zero server-side audio storage or speech models.
2. **Genie Agent (`app/services/genie.py`)**:
   - Uses the official `google-genai` SDK (`client.aio.models.generate_content`) with dynamic `FunctionDeclaration`s generated from `session.list_tools()` over the authenticated `/mcp` Streamable HTTP endpoint.
   - Persists multi-turn history in `conversation_sessions` and `conversation_messages`, strictly scoped to `user_id`.
3. **Backend Guardrails (`app/services/guardrails.py`)**:
   - **Diet & Allergen Enforcement**: Validates `dish_id` against `UserProfile.diet` (`veg`, `jain`, `eggetarian`, `nonveg`) and `UserProfile.allergens` (with singular/plural normalization) before `add_to_cart` executes. `veg` allows vegetarian dishes only; `jain` allows Jain-friendly vegetarian dishes only; `eggetarian` allows vegetarian and egg dishes while excluding meat/fish; `nonveg` places no vegetarian-only restriction while preserving allergen and budget checks.
   - **Budget Protection**: Warns when projected cart or preview totals exceed `UserProfile.default_budget`.
   - **Confirmation & ₹2,000 Rule**: `place_order` is blocked in backend code unless the user gives explicit confirmation after `preview_order`; orders exceeding `₹2,000` require an additional explicit confirmation step (`confirmation_stage`).
   - **Prompt-Injection Protection**: Sanitizes untrusted dataset strings (`description`, `name`, `dish_name`, `restaurant_name`) before passing tool results to Gemini.
4. **Authenticated MCP Server (`app/mcp_server.py`)**: Exposes the 8 commerce tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) over Streamable HTTP (`/mcp`) protected by `BearerAuthMCPMiddleware`, `TransportSecuritySettings`, and per-tool JWT checks.
5. **Shared Commerce & Order Lifecycle (`app/services/commerce.py`, `app/models.py`)**: Single source of truth for search, menu, cart, ETA (`prep_minutes` + Haversine travel), `OrderConfirmation` single-use/expiring fingerprinting, and the order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, plus `CANCELLED`, rejecting invalid transitions and preventing cancelled orders from advancing).
6. **Competition Evaluation (`eval/run_eval.py`)**: Executes the 40 official intents against `/api/eval/token`, `/api/genie/chat`, `/api/cart`, and `/api/genie/sessions/{id}/confirm`, reporting task success rate, constraint violations, average MCP tool calls, average response latency, and explicit cost availability status.
