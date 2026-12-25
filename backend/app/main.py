import asyncio
import sys
from contextlib import asynccontextmanager

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import agent, auth, carts, dishes, eval as eval_router, group_orders, memories, oauth as oauth_router, orders, restaurants, threads, users
from app.voice import router as voice_router
from app.core.config import get_settings
from app.core.database import check_database_connection
from app.core.exceptions import AppError, app_error_handler
from app.core.redis_client import close_redis, get_redis, init_redis
from app.mcp.server import mcp, mcp_auth
from app.observability.langsmith_tracing import init_langsmith
from app.services.simulator import run_order_simulator

settings = get_settings()
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    stop_event = asyncio.Event()
    sim_task = None
    if settings.ORDER_SIMULATOR_ENABLED:
        sim_task = asyncio.create_task(run_order_simulator(stop_event))
    init_langsmith()
    await init_redis()
    async with mcp_app.lifespan(app_instance):
        try:
            yield
        finally:
            await close_redis()
            if sim_task is not None:
                stop_event.set()
                await sim_task


app = FastAPI(
    title=settings.APP_NAME,
    version="0.3.0",
    description="Twiggy Genie Commerce API + Remote FastMCP Server (Step 3)",
    lifespan=lifespan,
)

app.add_exception_handler(AppError, app_error_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class _NormalizeMCPPathMiddleware:
    """Rewrite /mcp to /mcp/ internally so clients never hit a 307 redirect."""

    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path") == "/mcp":
            scope = dict(scope)
            scope["path"] = "/mcp/"
            if scope.get("raw_path") == b"/mcp":
                scope["raw_path"] = b"/mcp/"
        await self.asgi_app(scope, receive, send)


app.add_middleware(_NormalizeMCPPathMiddleware)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(restaurants.router, prefix="/api/v1")
app.include_router(dishes.router, prefix="/api/v1")
app.include_router(carts.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")
app.include_router(agent.router, prefix="/api/v1")
app.include_router(threads.router, prefix="/api/v1")
app.include_router(memories.router, prefix="/api/v1")
app.include_router(voice_router.router, prefix="/api/v1")
app.include_router(oauth_router.router, prefix="/api/v1")
app.include_router(group_orders.router)
app.include_router(eval_router.router)

# Expose RFC 9728 / OAuth 2.1 discovery metadata at root for MCP clients
if hasattr(mcp_auth, "get_routes"):
    _oauth_routes = mcp_auth.get_routes(mcp_path="/mcp")
    app.router.routes.extend(_oauth_routes)
    for _route in _oauth_routes:
        if getattr(_route, "path", None) == "/.well-known/oauth-protected-resource/mcp":
            app.add_route(
                "/.well-known/oauth-protected-resource",
                _route.endpoint,
                methods=["GET", "HEAD", "OPTIONS"],
            )
            break

# Mount FastMCP Streamable HTTP server at /mcp
app.mount("/mcp", mcp_app)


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


@app.get("/health/redis", tags=["health"])
async def redis_health_check() -> dict[str, str]:
    """Report Redis availability without failing core app health."""
    client = get_redis()
    if client is None:
        return {"status": "disabled", "backend": "in_memory_fallback"}
    try:
        await client.ping()
        return {"status": "ok", "backend": "redis"}
    except Exception:
        return {"status": "unavailable", "backend": "in_memory_fallback"}
