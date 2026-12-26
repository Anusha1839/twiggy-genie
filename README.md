# Twiggy Genie — Order Food from Any AI Assistant, over MCP

India AI Open Round 2 submission. Twiggy Genie is a full-stack AI food-ordering platform combining a FastAPI commerce backend, an authenticated Streamable HTTP MCP server (`/mcp`), a Gemini-powered conversational agent (**Genie**) with backend-enforced safety guardrails, and a responsive web + browser-voice interface.

- **Public Application**: `https://twiggy-genie-82e5.onrender.com`
- **Public Repository**: `https://github.com/Anusha1839/twiggy-genie`

---

## 1. Key Features

- **Authentication & User Isolation**: JWT + `bcrypt` signup/login (`/api/auth/signup`, `/api/auth/login`, `/api/auth/me`) with per-user profiles, carts, orders, order history, and Genie conversation sessions.
- **Dietary, Allergen & Budget Guardrails**: Supports `veg`, `jain`, `eggetarian`, and `nonveg` preferences, singular/plural allergen filtering (e.g. `peanut` / `peanuts`), default budget warnings, > ₹2,000 additional confirmation, and prompt-injection sanitization of untrusted restaurant/dish text.
- **Commerce API & Order Lifecycle**: Restaurant search with cuisine, diet, price, rating, and Haversine + prep-time ETA filters; menus; single-restaurant cart management; order preview/confirmation; and step-by-step lifecycle simulation (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, plus `CANCELLED`).
- **Authenticated MCP Server (`/mcp`)**: Official Python MCP SDK over Streamable HTTP exposing all 8 required tools with bearer-token authentication and DNS rebinding protection.
- **Genie Web Agent & UI**: Multi-turn Gemini function calling (`google-genai`), NDJSON streaming (`/api/genie/chat/stream`), live default **Live Tool-Call Trace** sidebar tab, **Cart** & **Order History** tabs (latest 3 orders + lifetime placed/cancelled counts + Clear History), Swiggy/Zomato-style restaurant/dish cards with `+` buttons, restaurant-mismatch confirmation prompt, Markdown rendering, and browser-based Voice Assistant (`SpeechRecognition` + `SpeechSynthesis` with text fallback).

---

## 2. Technology Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x
- **AI & MCP**: `google-genai` (`gemini-2.5-flash`), official Python `mcp` SDK (`MCPServer`, Streamable HTTP)
- **Database**: SQLite (local development with WAL mode) and Neon PostgreSQL (`psycopg[binary]`, production)
- **Auth & Security**: `PyJWT`, `bcrypt`, `TransportSecuritySettings`
- **Frontend**: Vanilla HTML5, CSS3, ES6 JavaScript (no external frontend frameworks or image CDNs)
- **Testing & Evaluation**: `pytest`, `httpx`, `eval/run_eval.py`

---

## 3. System Requirements & Local Setup

- **Python**: 3.11 or newer (tested on Python 3.13.2)
- **Node.js** *(optional)*: For `node --check app/static/app.js` syntax verification
- **Gemini API Key**: From Google AI Studio

### Installation

```powershell
git clone https://github.com/Anusha1839/twiggy-genie.git
cd twiggy-genie
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(On macOS/Linux, activate with `source .venv/bin/activate`.)*

---

## 4. Environment Configuration (`.env.example`)

Copy `.env.example` to `.env` and fill in your local values. Never commit `.env` or expose real secrets.

| Variable | Default / Example | Description |
|---|---|---|
| `APP_NAME` | `Twiggy Genie` | Application display name |
| `ENVIRONMENT` | `development` | Set to `production` on Render (enforces strong `SECRET_KEY`) |
| `DEBUG` | `false` | FastAPI debug flag |
| `DATABASE_URL` | `sqlite:///./twiggy_genie.db` | SQLite locally or Neon `postgresql://...?sslmode=require` in production |
| `SECRET_KEY` | `change-this-to-a-secure-random-secret-key` | JWT signing secret (must be ≥ 32 chars in production) |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Bearer token lifetime in minutes |
| `DATASET_DIR` | `data/twiggy_genie_v1` | Path to `restaurants.json`, `dishes.json`, and `intents.json` |
| `SEED_ON_STARTUP` | `true` | Idempotently seeds 120 restaurants and 3,000 dishes on startup |
| `ORDER_CONFIRMATION_EXPIRE_MINUTES` | `10` | Expiry window for `preview_order` confirmation IDs |
| `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` | Orders above ₹2,000 require an extra explicit confirmation step |
| `GEMINI_API_KEY` | `your-gemini-api-key-here` | Server-side Google Gemini API key (never exposed to browser JS) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model used for Genie function calling |
| `GEMINI_TIMEOUT_SECONDS` | `30.0` | Timeout per Gemini request |
| `MCP_SERVER_URL` | *(optional)* | Override MCP URL; on Render, Genie uses `http://127.0.0.1:$PORT/mcp` |
| `MCP_ALLOWED_HOSTS` | `127.0.0.1:*,localhost:*` | Allowed `Host` headers for MCP DNS rebinding protection |
| `MCP_ALLOWED_ORIGINS` | `http://127.0.0.1:*,http://localhost:*` | Allowed `Origin` headers for MCP Streamable HTTP |

---

## 5. Running Locally

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- **Genie Web UI**: `http://127.0.0.1:8000/`
- **Health Check**: `http://127.0.0.1:8000/health`
- **REST API Docs**: `http://127.0.0.1:8000/docs`
- **Authenticated MCP Endpoint**: `http://127.0.0.1:8000/mcp`

### Creating an Account & Logging In

1. Open `http://127.0.0.1:8000/` and click **Get Started** or **Sign Up** (or use `POST /api/auth/signup` and `POST /api/auth/login`).
2. Enter an email and password (minimum 6 characters; use the eye toggle to show/hide password).
3. After signing in, configure **Diet** (`veg`, `jain`, `eggetarian`, `nonveg`), **City**, **Allergens**, and **Default Budget (₹)** in **Your Food Preferences** and click **Save Profile**.

---

## 6. Evaluation Test Token (`POST /api/eval/token`) & `/mcp` Usage

Evaluators and automated MCP clients can mint a fresh isolated user with the submitted profile per request:

```bash
curl -X POST https://twiggy-genie-82e5.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":[],"city":"Hyderabad","budget":500}'
```

Expected `201 Created` response:

```json
{"token":"<jwt-bearer-token>"}
```

Use the token in the `Authorization` header for `/mcp` and all protected REST endpoints:

```text
Authorization: Bearer <token>
```

### Python MCP SDK Connection Example

```python
import asyncio
import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def main() -> None:
    base_url = "https://twiggy-genie-82e5.onrender.com"
    tok = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500},
        timeout=15.0,
    ).json()["token"]

    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {tok}"}, timeout=20.0) as http_client:
        async with streamable_http_client(f"{base_url}/mcp", http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                print([t.name for t in tools.tools])

asyncio.run(main())
```

---

## 7. MCP Tools & Order Confirmation Workflow

All 8 required tools on `/mcp` are authenticated per user and share the same backend commerce service:

1. `search_restaurants` — Search open restaurants by cuisine, diet suitability (`veg_only`, `jain_only`, `eggetarian_only`), max price, rating, city, and ETA.
2. `get_menu` — Retrieve a restaurant's menu with prices, dietary flags, spice levels, and allergens (excluding specified allergens).
3. `add_to_cart` — Add a dish to the user's cart after backend diet, allergen, closed-restaurant, and single-restaurant validation.
4. `view_cart` — Return the user's current cart items, subtotal, and total.
5. `preview_order` — Calculate final total and delivery ETA (`prep_minutes` + Haversine travel) and generate a single-use, expiring `confirmation_id` tied to the user and cart fingerprint.
6. `place_order` — Validate the `confirmation_id` (and `high_value_confirmation_id` when total > ₹2,000 — not expired, unused, same user, matching cart fingerprint), create the `Order` + `OrderItem` snapshot, increment lifetime placed count, and clear the cart atomically.
7. `track_order` — Return current status and details for a user-owned order.
8. `cancel_order` — Cancel an order in `PLACED`, `ACCEPTED`, or `PREPARING` state and increment lifetime cancelled count.

**Order Confirmation Safety Flow**:
`add_to_cart` → `view_cart` → `preview_order` (returns `confirmation_id`) → explicit user confirmation (for orders > ₹2,000, a second confirmation via `POST /api/orders/confirm-high-value` issues a single-use `high_value_confirmation_id` enforced by both REST `POST /api/orders` and MCP `place_order`) → `place_order`. Any cart change invalidates pending confirmation IDs.

---

## 8. Testing & Evaluation

### Automated Tests & JS Check

```powershell
node --check app/static/app.js
.\.venv\Scripts\python.exe -m pytest -v
```

Latest verified local result: **80 passed, 0 failed** (`tests/test_auth.py`, `test_commerce.py`, `test_dataset.py`, `test_deployment_config.py`, `test_eval.py`, `test_eval_runner.py`, `test_genie.py`, `test_mcp.py`, `test_profile.py`), and `node --check app/static/app.js` exited with `0`.

### 40-Intent Competition Evaluation

```powershell
.\.venv\Scripts\python.exe eval/run_eval.py --base-url https://twiggy-genie-82e5.onrender.com --delay 6.0 --test-confirm-flow
```

Reports `pass_percentage`, `constraint_violations`, `average_mcp_tool_calls`, `average_response_latency_ms`, `total_input_tokens`, `total_output_tokens`, and `cost` (calculated from Gemini `usage_metadata` when returned, or explicitly marked unavailable when missing).

---

## 9. Deployment (Render Free + Neon PostgreSQL)

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for step-by-step setup. Summary:
- **Database**: Neon Free PostgreSQL via `DATABASE_URL=postgresql://...?sslmode=require` (`init_db()` creates tables via SQLAlchemy `create_all`).
- **Web Service**: Render Free Web Service with start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`, Health Check Path `/health`, `ENVIRONMENT=production`, strong `SECRET_KEY`, `GEMINI_API_KEY`, and `GEMINI_MODEL=gemini-2.5-flash`.

---

## 10. Current Status & Limitations

- **Gemini Free-Tier Quotas**: Running all 40 intents rapidly can hit Gemini free-tier RPM/RPD limits (`429`) or transient upstream `502`/`520` responses; use `--delay 6.0` in `eval/run_eval.py`.
- **Voice Browser Support**: Browser `SpeechRecognition` / `webkitSpeechRecognition` works primarily in Chromium-based browsers over HTTPS or `localhost`; unsupported browsers fall back to the editable text input inside the voice bar.
- **Cost Metric**: `/api/genie/chat` does not expose raw Gemini token usage, so evaluation `cost` is explicitly reported as unavailable rather than estimated.

---

## 11. AI Usage Log

- **Development**: AI assistance (Antigravity) was used to scaffold and refine FastAPI routes, SQLAlchemy models (`UserOrderStats`), MCP tool wrappers, Genie orchestration (`google-genai`), backend guardrails, the responsive HTML/CSS/JS frontend, and `eval/run_eval.py`.
- **Testing & Debugging**: All generated code was reviewed against the competition dataset (`data/twiggy_genie_v1/`), verified with 80 automated `pytest` tests and `node --check`, and debugged through live local/Render inspection (including `get_menu` schema handling, cart quantity updates, `eggetarian` enforcement, confirmation-ID state machine, stale cart session expiration, voice-bar CSS cascade, and `POST /api/eval/token` contract alignment).
