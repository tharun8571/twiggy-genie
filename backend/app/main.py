from fastapi import FastAPI, HTTPException, status
from app.core.config import get_settings
from app.core.database import check_database_connection

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Twiggy Genie Backend Foundation (Step 1)",
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Report application liveness."""
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/health/db", tags=["health"])
def database_health_check() -> dict[str, str]:
    """Verify live Supabase PostgreSQL connectivity."""
    try:
        check_database_connection()
        return {"status": "ok", "database": "supabase_postgresql"}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {type(exc).__name__}",
        ) from exc
