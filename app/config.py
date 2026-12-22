"""Application configuration loaded from environment variables or .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings for Twiggy Genie."""

    APP_NAME: str = "Twiggy Genie"
    DEBUG: bool = False

    # SQLite for local dev; swap to postgresql://... for deployment
    DATABASE_URL: str = "sqlite:///./twiggy_genie.db"

    # Security settings (override SECRET_KEY in .env for production)
    SECRET_KEY: str = "dev-only-insecure-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Dataset configuration
    DATASET_DIR: str = "data/twiggy_genie_v1"
    SEED_ON_STARTUP: bool = True

    # Order confirmation safety
    ORDER_CONFIRMATION_EXPIRE_MINUTES: int = 10

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
