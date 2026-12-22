"""Pytest fixtures providing an isolated test database and FastAPI TestClient."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.mcp_server as mcp_server_module
from app.config import settings
from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def db_session():
    """Create a fresh in-memory SQLite database for each test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session, monkeypatch):
    """Provide a FastAPI TestClient wired to the isolated test database."""
    monkeypatch.setattr(settings, "SEED_ON_STARTUP", False)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    @contextmanager
    def override_get_mcp_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(mcp_server_module, "get_mcp_db", override_get_mcp_db)
    with TestClient(app, raise_server_exceptions=True) as test_client:
        yield test_client
    app.dependency_overrides.clear()
