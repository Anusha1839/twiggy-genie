# Twiggy Genie — Order Food from Any AI Assistant, over MCP

Twiggy Genie solves the problem of unsafe, unreliable AI food ordering by connecting a structured food-commerce backend, an authenticated Model Context Protocol (MCP) server, and a conversational web assistant (**Genie**). Users can search restaurants, check menus, manage carts, and place orders in natural language through the Genie web interface or from any external MCP-compatible AI client while backend guardrails enforce diet, allergen, budget, and confirmation rules.

- **Live Application**: https://twiggy-genie-82e5.onrender.com
- **Repository**: https://github.com/Anusha1839/twiggy-genie

---

## 1. Objective

The objective of Twiggy Genie is to build a cohesive three-part system—a **Twiggy Commerce API**, an **authenticated remote MCP server (`/mcp`)**, and a **Genie web assistant**—so users can order food conversationally with strict backend validation, per-user data isolation, and explicit order confirmation.

---

## 2. Implemented Features & Status

| Area | Status | Implemented Capabilities |
|---|---|---|
| **Authentication & Profiles** | Implemented | Email/password signup and login (`bcrypt` + JWT), per-user profile preferences (city, delivery address, diet: `veg` / `jain` / `eggetarian` / `nonveg`, allergens, default budget), and strict per-user data isolation. |
| **Commerce API & Order Lifecycle** | Implemented | Restaurant search and menu filtering (cuisine, diet, allergens, price, rating, Haversine + prep-time ETA), single-restaurant cart management, order preview, single-use confirmation placement, and order lifecycle tracking/simulation (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, plus `CANCELLED`). |
| **Safety Guardrails** | Implemented | Backend-enforced diet, allergen (with synonym and plural matching), budget, closed-restaurant, and prompt-injection protections; orders above ₹2,000 require a second explicit confirmation (`high_value_confirmation_id`). |
| **Authenticated MCP Server** | Implemented | Official Python MCP SDK Streamable HTTP server at `/mcp` with bearer-token authentication, DNS rebinding protection, and all 8 required tools. |
| **Genie Web Assistant** | Implemented | Multi-turn Gemini function calling (`google-genai`), clarifying questions for ambiguous requests, natural-language cart updates, NDJSON streaming (`/api/genie/chat/stream`), live MCP tool-call trace, interactive restaurant/dish cards, and browser-based voice input/output with text fallback. |
| **Evaluation Runner** | Implemented | Automated 40-intent evaluation (`eval/run_eval.py`) reporting task success, constraint violations, average MCP tool calls, latency, and token usage. |

---

## 3. Application Interface

- **Home**: Landing page introducing Twiggy Genie with direct links to sign up or log in.
- **Signup and Login**: Tabbed authentication view with password visibility toggle where new users create an account or existing users sign in.
- **User Profile and Preferences**: Inline preferences panel to save city, delivery address, dietary preference, allergens, and default budget.
- **Genie Chat**: Main conversational workspace with streaming replies, voice controls, and live MCP tool-call activity.
- **Restaurant and Menu Browsing**: Interactive restaurant and dish cards rendered inside Genie chat with prices, diet badges, allergen details, and `+` add-to-cart buttons.
- **Cart and Order Preview**: Live cart panel with item quantities, subtotal, total, Clear Cart, and an Order Preview card requiring explicit confirmation before placement.
- **Order History and Tracking**: Sidebar tab displaying the latest 3 visible orders, lifetime placed/cancelled counts, status updates, and Clear History.

---

## 4. Architecture & Components

Twiggy Genie connects three core components backed by a shared database layer. For detailed system architecture, database design, authentication flow, order lifecycle, Genie–MCP interaction, and deployment architecture, see [ARCHITECTURE.md](ARCHITECTURE.md).

1. **Twiggy Commerce API (`app/routes/`, `app/services/commerce.py`)**: FastAPI REST endpoints (`/api/auth/*`, `/api/profile`, `/api/eval/token`, `/api/restaurants`, `/api/restaurants/{id}/menu`, `/api/cart`, `/api/cart/items`, `/api/orders/preview`, `/api/orders/confirm-high-value`, `/api/orders`, `/api/orders/history`) and backend guardrails.
2. **Twiggy MCP Server (`app/mcp_server.py`)**: Authenticated Streamable HTTP MCP server at `/mcp` exposing the 8 commerce tools to Genie and external MCP clients.
3. **Genie Web Assistant (`app/services/genie.py`, `app/static/`)**: Conversational AI agent powered by Gemini function calling that executes MCP tools, streams live tool-call traces (`/api/genie/chat/stream`), and updates the web UI.
4. **Database Layer (`app/models.py`, `app/database.py`)**: SQLAlchemy 2.x ORM managing 14 tables across SQLite for local development and Neon PostgreSQL in production.

---

## 5. Technology Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`
- **Database**: SQLAlchemy 2.x, SQLite (local development), Neon PostgreSQL with `psycopg[binary]` (production)
- **AI & MCP**: `google-genai`, official Python `mcp` SDK (Streamable HTTP)
- **Authentication & Security**: `PyJWT`, `bcrypt`, `python-dotenv`, MCP `TransportSecuritySettings`
- **Frontend**: HTML5, CSS3, Vanilla JavaScript (ES6)
- **Testing & Evaluation**: `pytest`, `httpx`, `eval/run_eval.py`

---

## 6. MCP Endpoint & Tools

The authenticated Streamable HTTP endpoint is mounted at `/mcp` and requires `Authorization: Bearer <token>`.

1. `search_restaurants` — Search open restaurants by cuisine, diet suitability, max price, minimum rating, city, and max ETA.
2. `get_menu` — Retrieve a restaurant's menu filtered by diet, max price, and excluded allergens.
3. `add_to_cart` — Add a dish to the user's cart after backend diet, allergen, closed-restaurant, and single-restaurant checks.
4. `view_cart` — Return the authenticated user's current cart items, subtotal, and total.
5. `preview_order` — Calculate final total and delivery ETA, and issue a single-use, expiring `confirmation_id`.
6. `place_order` — Validate `confirmation_id` (and `high_value_confirmation_id` when total > ₹2,000), create the order, and clear the cart atomically.
7. `track_order` — Return current status and details for a user-owned order.
8. `cancel_order` — Cancel a user-owned order before it is out for delivery.

---

## 7. Dataset

The bundled dataset in `data/twiggy_genie_v1/` contains:

- **120 restaurants** across 6 Indian cities (`restaurants.json` / `restaurants.csv`)
- **3,000 dishes** (`dishes.json` / `dishes.csv`)
- **40 sample user intents** (`intents.json`)

Original dataset archive: https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip

---

## 8. Local Setup & Execution

1. **Clone the repository**
   ```bash
   git clone https://github.com/Anusha1839/twiggy-genie.git
   cd twiggy-genie
   ```

2. **Create and activate a virtual environment**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(On macOS/Linux: `source .venv/bin/activate`)*

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   Copy `.env.example` to `.env` and fill in the required values:

   | Variable | Example / Default | Purpose |
   |---|---|---|
   | `APP_NAME` | `Twiggy Genie` | Application display name |
   | `ENVIRONMENT` | `development` | Set to `production` in deployment |
   | `DEBUG` | `false` | FastAPI debug mode |
   | `DATABASE_URL` | `sqlite:///./twiggy_genie.db` | SQLite locally or PostgreSQL URL in production |
   | `SECRET_KEY` | `change-this-to-a-secure-random-secret-key` | JWT signing secret (`>= 32` chars in production) |
   | `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
   | `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token expiration in minutes |
   | `DATASET_DIR` | `data/twiggy_genie_v1` | Seed dataset directory |
   | `SEED_ON_STARTUP` | `true` | Seed restaurants and dishes on startup |
   | `ORDER_CONFIRMATION_EXPIRE_MINUTES` | `10` | Confirmation token lifetime in minutes |
   | `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` | Threshold requiring extra confirmation |
   | `GEMINI_API_KEY` | `your-gemini-api-key-here` | Server-side Google Gemini API key |
   | `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model for Genie |
   | `GEMINI_TIMEOUT_SECONDS` | `30.0` | Gemini request timeout |
   | `MCP_SERVER_URL` | *(optional)* | Override MCP URL when needed |
   | `MCP_ALLOWED_HOSTS` | `127.0.0.1:*,localhost:*` | Allowed hosts for MCP DNS rebinding protection |
   | `MCP_ALLOWED_ORIGINS` | `http://127.0.0.1:*,http://localhost:*` | Allowed origins for MCP Streamable HTTP |

5. **Run the application**
   ```bash
   uvicorn app.main:app --reload
   ```
   Open `http://127.0.0.1:8000/` and create an account through **Sign Up** (or use `POST /api/eval/token` with `{"diet":"veg","allergens":[],"city":"Hyderabad","budget":500}` to obtain an isolated `{"token":"..."}` bearer token for `/mcp` testing). For Render + Neon deployment steps, see [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md).

---

## 9. Demo Login Credentials

Use the following demo credentials (to be configured via **Sign Up** if not already created in the target environment):

- **Email**: `demo.twiggy@gmail.com`
- **Password**: `Twiggy@123`

---

## 10. How to Use Twiggy Genie

1. Open the live application (`https://twiggy-genie-82e5.onrender.com`) or your local server (`http://127.0.0.1:8000/`).
2. Click **Sign Up** (or **Create Account**) to register a new account, or click **Log In** using the demo credentials once configured.
3. In **Your Food Preferences**, enter your **City**, **Delivery Address**, **Dietary Preference**, **Allergens**, and **Default Budget**.
4. Click **Save Profile** to store your preferences. *(Saving your profile is not mandatory to access the dashboard, but it is recommended before searching because Genie uses these settings for dietary, allergen, and budget checks.)*
5. Go to **Chat with Genie** and enter a natural-language request (for example: `"Find me a vegetarian lunch under ₹300 without peanuts."`), then click **Send** (or use the microphone button for voice input).
6. Genie searches suitable restaurants and displays interactive restaurant cards; click **View Menu** (or ask Genie) to browse dish cards.
7. Click `+` on dish cards (or ask Genie) to add dishes to your cart, and adjust quantities or remove items via Genie or the **Cart** tab (**Cart Details**).
8. Ask Genie to preview your order (for example: `"Preview my order"`) to generate the **Order Preview**.
9. Review the order items, total amount, and estimated delivery time in **Order Preview** (or Genie's summary).
10. Click **Confirm & Place Order** (or reply with an explicit confirmation in chat) when ready. Orders above ₹2,000 require an additional confirmation (**Confirm High-Value Order (> ₹2,000)**).
11. Open the **Order History** tab (or ask Genie to track an order) to check recent orders, lifetime placed/cancelled counts, and order status.

---

## 11. Evaluation Results

The evaluation script (`eval/run_eval.py`) runs the 40 sample intents end to end and reports task success, constraint violations, average MCP tool calls, latency, and token usage.

Latest full live evaluation against `https://twiggy-genie-82e5.onrender.com` (see [EVALUATION_REPORT.md](EVALUATION_REPORT.md) and [`eval/eval_report_full_rerun.json`](eval/eval_report_full_rerun.json)):

- **Sample Intents Passed**: **40 / 40**
- **Task Success Rate**: **100%**
- **Constraint Violations**: **0**
- **Average MCP Tool Calls**: **2.95**
- **Average Response Latency**: **13,490.41 ms**
- **Token Usage**: 493,993 input tokens / 7,662 output tokens
- **Estimated Cost**: Unavailable for the configured model pricing (`gemini-3.5-flash-lite`)

---

## Key Engineering Challenges & Solutions

- **High-Value Order Confirmation Security**: Orders above ₹2,000 initially risked bypassing the extra confirmation through direct REST or MCP `place_order` calls. We enforced the second confirmation directly in the commerce backend using single-use tokens bound to user ownership, the original confirmation, cart fingerprint validation, and expiry checks with atomic consumption.
- **Allergen Metadata and Synonym Handling**: Variations in allergen names (such as `wheat`/`gluten`, `milk`/`dairy`, and `groundnut`/`peanut`) alongside missing (`null`) allergen metadata risked unsafe recommendations. We added canonical synonym normalization in the guardrails, treated unknown allergen metadata as unverified rather than safe, and enforced saved profile allergen filters across both REST and MCP endpoints.
- **Prompt-Injection Protection**: Malicious instructions embedded inside restaurant or dish descriptions could attempt to override assistant behaviour. We implemented untrusted text sanitization (`sanitize_untrusted_text()`) while keeping dietary, allergen, and budget rules enforced in backend code rather than relying on prompts alone.
- **Order History Clearing**: Clearing order history needed to remove completed and cancelled orders from the user's view without deleting underlying database records or altering active orders and lifetime counts. We introduced a per-user `hidden_order_history` table so active orders and lifetime statistics remain intact.
- **Menu Rendering and Restaurant Matching**: Substring restaurant-name matching and later empty `get_menu` responses could misattribute or overwrite dish cards in chat. We replaced substring checks with word-boundary matching and preserved valid menu state per restaurant.
- **Evaluation and Gemini Reliability**: The initial live evaluation hit one transient TLS error (`39/40`). After an independent retry of that intent, fixes to `max_total` and `eggetarian` evaluation checks, and transient Gemini retry handling, a fresh full live rerun achieved `40/40 (100%)` with `0` constraint violations.
- **Local and Production Database Compatibility**: SQLAlchemy 2.x models and environment-driven `DATABASE_URL` configuration allow the same schema to run smoothly on local SQLite and production Neon PostgreSQL (`psycopg[binary]`).

---

## 12. Future Enhancements

*(Planned possibilities — not currently implemented)*

- Hindi and Hinglish conversational support
- Additional Indian regional languages
- Group food ordering through shared links
- Preference memory based on previous orders
- Live order status updates directly within chat
- More personalized recommendations based on time of day and user preferences

---

## AI Usage Log

AI tools were used during development to support:
- Technical research, architecture planning, debugging assistance and code review.
- Documentation preparation, test planning and improvement of implementation quality.

AI-generated suggestions were reviewed, adapted and tested as part of the development process. Final implementation decisions and project verification were performed by the developer.
