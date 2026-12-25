from functools import lru_cache
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    APP_NAME: str = "Twiggy Genie API"
    APP_ENV: str = "development"
    DATABASE_URL: str = ""

    # Supabase Auth
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    # Commerce & Delivery
    ORDER_CONFIRMATION_EXPIRE_MINUTES: int = 10
    HIGH_VALUE_ORDER_THRESHOLD: float = 2000.0
    DELIVERY_AVERAGE_SPEED_KMPH: float = 25.0
    DELIVERY_BUFFER_MINUTES: int = 5
    GROUP_ORDER_DEFAULT_EXPIRE_MINUTES: int = 120
    FRONTEND_BASE_URL: str = "http://localhost:3000"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    def cors_origins_list(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        fb = self.FRONTEND_BASE_URL.strip().rstrip("/")
        if fb and fb not in origins:
            origins.append(fb)
        return origins

    # Background Order Simulator
    ORDER_SIMULATOR_ENABLED: bool = False
    ORDER_SIMULATOR_INTERVAL_SECONDS: int = 30

    # Google ADK & Gemini
    GOOGLE_API_KEY: str = ""
    GENIE_MODEL: str = "gemini-3.5-flash-lite"
    GOOGLE_GENAI_USE_VERTEXAI: str = "FALSE"
    MCP_SERVER_URL: str = "http://127.0.0.1:8000/mcp/"
    MCP_OAUTH_ENABLED: bool = True
    MCP_PUBLIC_BASE_URL: str = ""

    def mcp_public_base_url(self) -> str:
        """Return public origin URL of this backend for MCP OAuth discovery."""
        if self.MCP_PUBLIC_BASE_URL.strip():
            return self.MCP_PUBLIC_BASE_URL.strip().rstrip("/")
        url = self.MCP_SERVER_URL.strip().rstrip("/")
        if url.endswith("/mcp"):
            url = url[:-4].rstrip("/")
        return url

    # Gemini Live Voice
    GEMINI_LIVE_MODEL: str = "gemini-3.8-live"
    GEMINI_LIVE_API_VERSION: str = "v1beta"
    GEMINI_LIVE_ENABLED: bool = True

    # Redis (Upstash / Redis-compatible)
    REDIS_ENABLED: bool = False
    REDIS_URL: str = ""
    REDIS_SOCKET_CONNECT_TIMEOUT: int = 3
    REDIS_SOCKET_TIMEOUT: int = 3
    REDIS_CACHE_ENABLED: bool = True
    REDIS_RATE_LIMIT_ENABLED: bool = True
    REDIS_RESTAURANT_CACHE_TTL: int = 300
    REDIS_MENU_CACHE_TTL: int = 180
    REDIS_DISH_CACHE_TTL: int = 300

    # LangSmith Observability
    LANGSMITH_ENABLED: bool = False
    LANGSMITH_TRACING: bool = True
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"
    LANGSMITH_PROJECT: str = "twiggy-genie"
    LANGSMITH_AGENT_ID: str = "twiggy-genie"
    LANGSMITH_AGENT_ENVIRONMENT: str = "development"

    # Cloudinary
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if value and value.startswith("sqlite"):
            raise ValueError("SQLite is not permitted. Use Supabase PostgreSQL.")
        return value

    def require_database_url(self) -> str:
        """Return a normalized SQLAlchemy psycopg URL or raise if missing/placeholder."""
        if not self.DATABASE_URL:
            raise RuntimeError(
                "DATABASE_URL is not set. Configure backend/.env with your Supabase PostgreSQL URI."
            )
        if "[YOUR-DATABASE-PASSWORD]" in self.DATABASE_URL or "YOUR_PASSWORD" in self.DATABASE_URL:
            raise RuntimeError(
                "DATABASE_URL still contains a placeholder password. Replace it in backend/.env."
            )
        url = self.DATABASE_URL
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
