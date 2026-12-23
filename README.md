# Twiggy Genie — Order Food from Any AI Assistant, over MCP

Stages 1–3 of the India AI Open Round 2 project:
- **Stage 1**: Authentication (JWT + bcrypt), user profiles, SQLAlchemy models, dataset seeding (`data/twiggy_genie_v1/`), and `POST /api/eval/token`.
- **Stage 2**: Commerce REST API + authenticated Streamable HTTP MCP server at `/mcp` with 8 tools and confirmation-ID safety.
- **Stage 3**: AI-powered **Genie** web agent using the `google-genai` SDK, MCP tool calling, backend-enforced guardrails, and an HTML/CSS/JS web interface.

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
├── tests/                       # Pytest suite (36 tests)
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

## Render + Neon Free Deployment

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for the complete Render Free Web Service + Neon Free PostgreSQL deployment guide.
