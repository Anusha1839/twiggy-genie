"""Database engine, session factory, and base model setup."""

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings


def normalize_database_url(database_url: str) -> str:
    """Normalize postgres:// URLs to postgresql:// for SQLAlchemy 2.x compatibility."""
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


def create_db_engine(database_url: str):
    """Create a SQLAlchemy engine configured for SQLite (local) or PostgreSQL (Neon)."""
    normalized = normalize_database_url(database_url)
    if normalized.startswith("sqlite"):
        is_memory = ":memory:" in normalized
        if not is_memory:
            raw_path = normalized.replace("sqlite:///", "", 1)
            if raw_path:
                Path(raw_path).expanduser().resolve().parent.mkdir(
                    parents=True, exist_ok=True
                )

        eng = create_engine(
            normalized,
            connect_args={"check_same_thread": False, "timeout": 15},
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA busy_timeout=5000;")
                cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

        return eng

    # PostgreSQL (e.g. Neon free tier): pre-ping + recycle handles serverless idle disconnects
    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_recycle=300,
    )


engine = create_db_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that provides a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all database tables if they do not exist."""
    # Import models so SQLAlchemy registers every table before create_all
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
