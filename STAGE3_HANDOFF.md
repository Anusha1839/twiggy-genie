# Stage 3 Handoff — Twiggy Genie (AI-Powered Genie Agent)

## 1. Gemini API Setup & Environment Variables

- **SDK**: `google-genai>=1.0.0` (installed `3.12.0`).
- **Environment Variables** (`.env.example`):
  - `GEMINI_API_KEY`: Gemini API key (loaded via `app/config.py`, never hardcoded, never logged, never exposed to frontend JS).
  - `GEMINI_MODEL`: Default `gemini-2.5-flash`.
  - `GEMINI_TIMEOUT_SECONDS`: Default `30.0`.
  - `MCP_SERVER_URL`: Optional override; defaults to `<request.base_url>/mcp`.
  - `HIGH_VALUE_ORDER_THRESHOLD`: Default `2000.0`.
- **Error Handling** (`app/services/genie.py`): Handles missing key (`503`), invalid API key (`502`), rate-limit (`429`), unavailable model (`502`), network errors (`502`), and timeouts (`504`) with user-friendly messages and zero secret leakage.

## 2. Agent Architecture & MCP Connection

- `app/services/genie.py` connects to `/mcp` via `mcp.client.streamable_http.streamable_http_client` and `ClientSession`, forwarding the authenticated user's `Authorization: Bearer <token>` header.
- **Exact 8 MCP Tools Exposed at `/mcp`**:
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`
- Tool schemas are converted from `input_schema` (with `inputSchema` fallback) into `google.genai.types.FunctionDeclaration`s. `genie.py` also exposes `update_cart_item(dish_id, quantity)` to Gemini (calling `view_cart` → `commerce.update_cart_item` → `view_cart`) so quantity changes like `"make it 1"` update quantities cleanly without duplicating items.

## 3. Authentication & Conversation History

- All `/api/genie/*` routes require `get_current_user` (JWT Bearer token).
- `ConversationSession` and `ConversationMessage` (`app/models.py`) persist multi-turn history and confirmation state per `user_id`.
- `GET /api/genie/sessions` lists the logged-in user's sessions; `GET /api/genie/sessions/{session_id}` returns history (`403 Forbidden` for other users). On login, `restoreLatestSession()` in `app/static/app.js` restores the user's latest non-empty conversation.
- Recent entity IDs (`restaurant_id`, `dish_id`, `order_id`) are passed via `system_instruction` rather than appending `[Tool history: ...]` into `role="model"` turns, preventing Gemini from imitating fake tool logs.

## 4. Order Confirmation & ₹2,000 Rule

- `preview_order` stores `pending_confirmation_id` and `pending_total` on `ConversationSession` and returns the preview summary.
- `place_order` is blocked in backend code unless `is_explicit_confirmation(user_message)` is true and `pending_confirmation_id` is active.
- Orders `<= ₹2,000` follow the single-confirmation flow; orders `> ₹2,000` set `confirmation_stage = 1` on the first confirmation and require a second explicit confirmation before calling `place_order`.
- Modifying the cart clears `pending_confirmation_id` and resets `confirmation_stage = 0`. `commerce.place_order` also validates user ownership, expiry, single-use (`is_used`), and SHA-256 `cart_fingerprint`.

## 5. Guardrails & Prompt-Injection Protection

- **Dietary & Allergen Enforcement** (`app/services/guardrails.py`, `app/services/commerce.py`):
  - `commerce.add_to_cart` (used by both REST `POST /api/cart/items` and MCP `add_to_cart`) and `validate_add_to_cart_for_user` enforce diet (`veg`, `nonveg`, `jain`) and normalized allergens (`normalize_allergen_term`, handling singular/plural variants such as `peanut`/`peanuts` and `tree_nut`/`tree nuts`).
  - `genie.py` merges `UserProfile.allergens` into `get_menu(exclude_allergens=...)` automatically.
- **Budget**: Warns when projected cart or preview totals exceed `UserProfile.default_budget`.
- **Prompt Injection**: `sanitize_untrusted_text` strips instruction-override patterns—including all 3 real dataset injection templates in `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, and `R118`—while preserving legitimate description text and enforcing backend address/confirmation rules.

## 6. Frontend Structure & Streaming Tool-Call Trace

- **Static UI** (`app/static/index.html`, `style.css`, `app.js`): Served at `GET /` and `/static/*`. Includes Auth/Profile bar, Chat panel, live Cart panel, Order Preview card with explicit Confirm button, and a chronological **Tool-Call Trace** panel.
- **Streaming Endpoint** (`POST /api/genie/chat/stream`): Streams NDJSON `trace` events (`running` → `success`/`error`/`blocked` with human-readable labels, MCP tool names, sanitized args, and concise summaries) and the final `done` payload.
- **Stage 3 Endpoints** (`app/routes/genie.py`):
  - `POST /api/genie/chat`
  - `POST /api/genie/chat/stream`
  - `GET /api/genie/sessions`
  - `GET /api/genie/sessions/{session_id}`
  - `POST /api/genie/sessions/{session_id}/confirm`

## 7. How to Run Locally & Test Results

Run server:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
Run full test suite:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
Actual result: **36 passed, 0 failed in 60.59s** across `tests/test_auth.py`, `tests/test_commerce.py`, `tests/test_dataset.py`, `tests/test_eval.py`, `tests/test_genie.py`, `tests/test_mcp.py`, and `tests/test_profile.py`.

## 8. Known Limitations & Remaining Work for Stage 4

- Automated tests use scripted `_SequenceGeminiClient` mocks for Gemini while running real `/mcp` tool calls; live Gemini responses require a valid `GEMINI_API_KEY` in `.env`.
- Stage 4: End-to-end evaluation runner against `data/twiggy_genie_v1/intents.json` (at least 25 intents) and deployment hardening.

## 9. Development, Debugging & AI Usage Log

- **Key Fixes Applied During Stage 3**:
  1. Added `BaseExceptionGroup` unwrapping in `genie.py` so `429`/`504` Gemini errors surface with their true status codes.
  2. Switched MCP schema extraction to `input_schema` (snake_case for `mcp==2.4.0`) so `get_menu` receives `restaurant_id` and `add_to_cart` receives `dish_id`.
  3. Added `update_cart_item` handling and `GET /api/genie/sessions` + `restoreLatestSession()` for multi-turn quantity updates and chat history restoration.
  4. Enforced normalized allergen checks directly in `commerce.add_to_cart` (covering REST, MCP, and Genie) and switched MCP tool errors to `ToolError`.
  5. Moved prior tool context out of `role="model"` text into `system_instruction` and added `POST /api/genie/chat/stream` for live chronological tool traces.
  6. Expanded `INJECTION_PATTERNS` to strip all 8 real dataset prompt injections (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`).
- **AI Usage Log**: AI assisted with implementing `guardrails.py`, `genie.py`, `routes/genie.py`, `app/static/*`, regression tests, and documentation. All 36 tests were executed and verified locally.
