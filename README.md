# Twiggy Genie — Order Food from Any AI Assistant, over MCP

India AI Open Round 2 project:
- **Public Application**: `https://twiggy-genie-82e5.onrender.com`
- **Public Repository**: `https://github.com/Anusha1839/twiggy-genie`
- **Stage 1**: Authentication (JWT + bcrypt), user profiles (`veg`, `jain`, `eggetarian`, `nonveg`, searchable city & allergen pickers), SQLAlchemy models, dataset seeding (`data/twiggy_genie_v1/`), and `POST /api/eval/token`.
- **Stage 2**: Commerce REST API (including `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` order lifecycle simulator) + authenticated Streamable HTTP MCP server at `/mcp` with 8 tools and confirmation-ID safety.
- **Stage 3**: AI-powered **Genie** web agent using the `google-genai` SDK, MCP tool calling, backend-enforced guardrails, responsive HTML/CSS/JS web interface, and browser-based Voice Assistant (Web Speech API + SpeechSynthesis).
- **Stage 4**: Render Free + Neon PostgreSQL deployment configuration and 40-intent competition evaluation (`eval/run_eval.py`).

## Project Structure

```
twiggy-genie/
├── app/
│   ├── main.py                  # FastAPI app, lifespan, static UI & /mcp mount
│   ├── config.py                # Environment-based configuration
│   ├── database.py              # SQLAlchemy engine & session dependency
│   ├── models.py                # ORM models (Users, Profiles, Restaurants, Dishes, Carts, Orders, OrderConfirmations, Conversations)
│   ├── schemas.py               # Pydantic validation & response schemas
│   ├── auth.py                  # bcrypt password hashing & JWT bearer auth
│   ├── mcp_server.py            # Authenticated MCPServer (Streamable HTTP at /mcp)
│   ├── routes/
│   │   ├── health.py            # GET /health
│   │   ├── auth.py              # /api/auth/signup, /login, /me
│   │   ├── profile.py           # /api/profile (GET, POST, PUT)
│   │   ├── eval.py              # POST /api/eval/token
│   │   ├── commerce.py          # /api/restaurants, /api/cart, /api/orders
│   │   └── genie.py             # /api/genie/chat, /chat/stream, /sessions
│   ├── services/
│   │   ├── dataset_loader.py    # Validation & idempotent dataset seeder
│   │   ├── eta.py               # Prep time + Haversine distance travel ETA
│   │   ├── commerce.py          # Shared commerce & confirmation-ID business logic
│   │   ├── guardrails.py        # Diet, allergen, budget, ₹2,000, and prompt-injection guardrails
│   │   └── genie.py             # Gemini function calling + MCP client + confirmation state machine
│   └── static/
│       ├── index.html           # Genie web chat UI
│       ├── style.css            # Responsive styling
│       └── app.js               # Chat, tool-trace, cart, and order-preview client logic
├── data/twiggy_genie_v1/        # Official competition dataset (120 restaurants, 3000 dishes)
├── eval/run_eval.py             # 40-intent competition evaluation runner
├── tests/                       # Pytest suite (60 tests)
├── .env.example
├── .gitignore
├── requirements.txt
├── ARCHITECTURE.md
└── STAGE3_HANDOFF.md
```

## Quick Start

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure `.env`**:
   Copy `.env.example` to `.env`, set `SECRET_KEY`, and set your `GEMINI_API_KEY` (and optionally `GEMINI_MODEL=gemini-2.5-flash`).

3. **Run the server**:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
   - Genie Web UI: `http://127.0.0.1:8000/`
   - REST API Docs: `http://127.0.0.1:8000/docs`
   - Authenticated MCP Endpoint: `http://127.0.0.1:8000/mcp`

4. **Run all tests**:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v
   ```

5. **Run the 40-intent evaluation**:
   ```powershell
   .\.venv\Scripts\python.exe eval/run_eval.py --base-url http://127.0.0.1:8000 --delay 6.0 --test-confirm-flow
   ```
   Measures task success rate, constraint violations, average MCP tool calls, average response latency (ms), and reports cost as unavailable when token usage/pricing is not exposed by `/api/genie/chat`.

## Render + Neon Free Deployment

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for the complete Render Free Web Service + Neon Free PostgreSQL deployment guide.
