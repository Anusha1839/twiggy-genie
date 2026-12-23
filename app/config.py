"""Application configuration loaded from environment variables or .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_INSECURE_SECRET = "dev-only-insecure-secret-change-me"


def _parse_csv_list(raw: str) -> list[str]:
    """Parse a comma-separated setting into a clean list, rejecting unrestricted '*'."""
    items: list[str] = []
    for part in (raw or "").split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        if cleaned in {"*", "*:*", "http://*", "https://*"}:
            raise ValueError(
                f"Unrestricted wildcard '{cleaned}' is not permitted in MCP security settings."
            )
        items.append(cleaned)
    return items


class Settings(BaseSettings):
    """Central settings for Twiggy Genie."""

    APP_NAME: str = "Twiggy Genie"
    ENVIRONMENT: str = "development"  # Set to "production" on Render
    DEBUG: bool = False

    # SQLite for local dev; Neon PostgreSQL URL (postgresql://...) for Render deployment
    DATABASE_URL: str = "sqlite:///./twiggy_genie.db"

    # Security settings (MUST override SECRET_KEY in production)
    SECRET_KEY: str = DEV_INSECURE_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Dataset configuration
    DATASET_DIR: str = "data/twiggy_genie_v1"
    SEED_ON_STARTUP: bool = True

    # Order confirmation safety
    ORDER_CONFIRMATION_EXPIRE_MINUTES: int = 10
    HIGH_VALUE_ORDER_THRESHOLD: float = 2000.0

    # Gemini API (Stage 3 Genie Agent)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: float = 30.0
    MCP_SERVER_URL: str = ""

    # Render automatically injects RENDER_EXTERNAL_HOSTNAME (e.g. twiggy-genie.onrender.com)
    RENDER_EXTERNAL_HOSTNAME: str = ""

    # MCP DNS rebinding protection (comma-separated, no unrestricted '*' allowed)
    MCP_ALLOWED_HOSTS: str = "127.0.0.1:*,localhost:*"
    MCP_ALLOWED_ORIGINS: str = "http://127.0.0.1:*,http://localhost:*"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_mcp_allowed_hosts(self) -> list[str]:
        hosts = _parse_csv_list(self.MCP_ALLOWED_HOSTS)
        render_host = self.RENDER_EXTERNAL_HOSTNAME.strip()
        if render_host:
            if render_host in {"*", "*:*"}:
                raise ValueError("Unrestricted wildcard is not permitted in RENDER_EXTERNAL_HOSTNAME.")
            if render_host not in hosts:
                hosts.append(render_host)
        return hosts

    def get_mcp_allowed_origins(self) -> list[str]:
        origins = _parse_csv_list(self.MCP_ALLOWED_ORIGINS)
        render_host = self.RENDER_EXTERNAL_HOSTNAME.strip()
        if render_host:
            https_origin = f"https://{render_host}"
            if https_origin not in origins:
                origins.append(https_origin)
        return origins

    def validate_production_security(self) -> None:
        """Fail fast in production if insecure defaults or unrestricted wildcards are configured."""
        self.get_mcp_allowed_hosts()
        self.get_mcp_allowed_origins()

        if self.ENVIRONMENT.strip().lower() == "production":
            if (
                not self.SECRET_KEY
                or self.SECRET_KEY == DEV_INSECURE_SECRET
                or len(self.SECRET_KEY) < 32
            ):
                raise RuntimeError(
                    "Production startup blocked: SECRET_KEY must be set to a strong "
                    "random secret (at least 32 characters)."
                )


settings = Settings()
