"""FastAPI application entrypoint for Twiggy Genie (Stages 1, 2 & 3)."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal, init_db
from app.mcp_server import build_mcp_http_app, build_mcp_transport_security, mcp
from app.routes import auth, commerce, eval as eval_routes, genie, health, profile
from app.services.dataset_loader import seed_database

STATIC_DIR = Path(__file__).resolve().parent / "static"

# Build the Streamable HTTP app once so mcp.session_manager is initialized
mcp_http_app = build_mcp_http_app()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate production security, initialize database, seed dataset, and run MCP."""
    settings.validate_production_security()
    init_db()
    if settings.SEED_ON_STARTUP:
        db = SessionLocal()
        try:
            seed_database(db, settings.DATASET_DIR)
        finally:
            db.close()

    # Allow TestClient / repeated lifespan runs to get a fresh StreamableHTTP session manager
    existing_mgr = getattr(mcp._lowlevel_server, "_session_manager", None)
    if existing_mgr is not None and getattr(existing_mgr, "_has_started", False):
        mcp._lowlevel_server._session_manager = None
        mcp_http_app.app = mcp.streamable_http_app(
            streamable_http_path="/mcp",
            transport_security=build_mcp_transport_security(),
        )

    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.3.0",
    description="Twiggy Genie Commerce API, MCP Server, and AI Web Agent.",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(eval_routes.router)
app.include_router(commerce.router)
app.include_router(genie.router)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_web_ui():
    """Serve the Genie web chat interface."""
    return FileResponse(STATIC_DIR / "index.html")


# Mount at "/" so the internal "/mcp" route matches /mcp directly without 307 redirects
app.mount("/", mcp_http_app)
