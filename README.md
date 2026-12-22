# Twiggy Genie — Stage 1 & 2

Order food from any AI assistant, over MCP.  
This repository contains **Stage 1** (authentication, user profiles, database models, dataset seeding, eval token endpoint) and **Stage 2** (Twiggy Commerce REST API + authenticated Streamable HTTP MCP server at `/mcp`).

## Project Structure

```
twiggy-genie/
├── app/
│   ├── main.py                  # FastAPI app, lifespan & /mcp mount
│   ├── config.py                # Environment-based configuration
│   ├── database.py              # SQLAlchemy engine & session dependency
│   ├── models.py                # ORM models (Users, Profiles, Restaurants, Dishes, Carts, Orders, OrderConfirmations)
│   ├── schemas.py               # Pydantic validation & response schemas
│   ├── auth.py                  # bcrypt password hashing & JWT bearer auth
│   ├── mcp_server.py            # Authenticated MCPServer (Streamable HTTP at /mcp)
│   ├── routes/
│   │   ├── health.py            # GET /health
│   │   ├── auth.py              # /api/auth/signup, /login, /me
│   │   ├── profile.py           # /api/profile (GET, POST, PUT)
│   │   ├── eval.py              # POST /api/eval/token
│   │   └── commerce.py          # /api/restaurants, /api/cart, /api/orders
│   └── services/
│       ├── dataset_loader.py    # Validation & idempotent dataset seeder
│       ├── eta.py               # Prep time + Haversine distance travel ETA
│       └── commerce.py          # Shared commerce & confirmation-ID business logic
├── data/twiggy_genie_v1/        # Official competition dataset (120 restaurants, 3000 dishes)
├── tests/                       # Pytest suite (Stage 1 + Commerce + real MCP client)
├── .env.example
├── .gitignore
├── requirements.txt
├── ARCHITECTURE.md
├── STAGE1_HANDOFF.md
└── STAGE2_HANDOFF.md
```

## Quick Start

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and set a strong `SECRET_KEY`.

3. **Run the API + MCP server** (automatically creates tables and seeds `data/twiggy_genie_v1`):
   ```powershell
   uvicorn app.main:app --reload
   ```
   - REST API docs: `http://127.0.0.1:8000/docs`
   - Authenticated MCP endpoint (Streamable HTTP): `http://127.0.0.1:8000/mcp`

4. **Run tests**:
   ```powershell
   pytest -v
   ```
