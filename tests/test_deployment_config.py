"""Stage 4 Task 1 tests: Render + Neon deployment config, PostgreSQL driver, and MCP security."""

from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.config import DEV_INSECURE_SECRET, Settings
from app.database import create_db_engine, normalize_database_url
from app.mcp_server import build_mcp_transport_security
from app.routes.genie import _resolve_mcp_url


def test_production_rejects_default_or_short_secret_key():
    """Production mode must fail fast if SECRET_KEY is default or shorter than 32 chars."""
    s_default = Settings(ENVIRONMENT="production", SECRET_KEY=DEV_INSECURE_SECRET)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s_default.validate_production_security()

    s_short = Settings(ENVIRONMENT="production", SECRET_KEY="too-short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s_short.validate_production_security()

    s_valid = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="a" * 32,
        RENDER_EXTERNAL_HOSTNAME="twiggy-genie.onrender.com",
    )
    s_valid.validate_production_security()


def test_mcp_transport_security_render_hostname_and_no_wildcards(monkeypatch):
    """Unrestricted '*' wildcards must be rejected; RENDER_EXTERNAL_HOSTNAME is auto-allowed."""
    with pytest.raises(ValueError, match="Unrestricted wildcard"):
        Settings(MCP_ALLOWED_HOSTS="*").get_mcp_allowed_hosts()

    with pytest.raises(ValueError, match="Unrestricted wildcard"):
        Settings(MCP_ALLOWED_ORIGINS="https://*").get_mcp_allowed_origins()

    from app import config as config_mod

    monkeypatch.setattr(
        config_mod.settings, "RENDER_EXTERNAL_HOSTNAME", "twiggy-genie.onrender.com"
    )
    ts = build_mcp_transport_security()
    assert ts.enable_dns_rebinding_protection is True
    assert "twiggy-genie.onrender.com" in ts.allowed_hosts
    assert "https://twiggy-genie.onrender.com" in ts.allowed_origins


def test_postgresql_url_normalization_and_psycopg_driver():
    """postgres:// URLs normalize to postgresql:// and use psycopg (v3) with pre-ping."""
    raw = "postgres://user:pass@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require"
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql://")

    engine = create_db_engine(raw)
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.driver == "psycopg"
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()


def test_sqlite_wal_mode_preserved_for_local_dev(tmp_path):
    """Local file-backed SQLite still enables WAL mode and foreign_keys=ON."""
    db_file = tmp_path / "local_data" / "twiggy_genie.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    try:
        with engine.connect() as conn:
            mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
            fk = conn.execute(text("PRAGMA foreign_keys;")).scalar()
            assert str(mode).lower() == "wal"
            assert fk == 1
    finally:
        engine.dispose()


def test_genie_resolves_local_mcp_url_on_render_port(monkeypatch):
    """When PORT is set (Render) and MCP_SERVER_URL is unset, Genie uses http://127.0.0.1:$PORT/mcp."""
    from app import config as config_mod

    monkeypatch.setattr(config_mod.settings, "MCP_SERVER_URL", "")
    monkeypatch.setenv("PORT", "10000")
    fake_req = SimpleNamespace(base_url="https://twiggy-genie.onrender.com/")
    assert _resolve_mcp_url(fake_req) == "http://127.0.0.1:10000/mcp"


def test_mcp_host_header_dns_rebinding_protection(client):
    """Requests to /mcp with a disallowed Host header must be rejected (421)."""
    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
    ).json()["access_token"]

    resp = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Host": "evil-attacker.example",
            "Content-Type": "application/json",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert resp.status_code == 421
