import os
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams

from app.agent.prompts import GENIE_SYSTEM_PROMPT
from app.core.config import get_settings
from app.core.exceptions import AppError

_session_service: DatabaseSessionService | None = None


def get_session_service() -> DatabaseSessionService:
    """Return singleton ADK DatabaseSessionService backed by Supabase PostgreSQL."""
    global _session_service
    if _session_service is None:
        db_url = get_settings().require_database_url()
        async_url = db_url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1).replace(
            "sslmode=require", "ssl=require"
        )
        _session_service = DatabaseSessionService(db_url=async_url)
    return _session_service


def build_genie_runner(bearer_token: str, memory_context: str = "") -> tuple[Runner, McpToolset]:
    """Create a per-request ADK Runner wired to the authenticated FastMCP server."""
    settings = get_settings()
    if not settings.GOOGLE_API_KEY or "YOUR_GEMINI_API_KEY" in settings.GOOGLE_API_KEY:
        raise AppError(
            status_code=503,
            code="GEMINI_API_KEY_MISSING",
            message="GOOGLE_API_KEY is not configured in backend/.env.",
        )

    os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = settings.GOOGLE_GENAI_USE_VERTEXAI

    toolset = McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=settings.MCP_SERVER_URL,
            headers={"Authorization": f"Bearer {bearer_token}"},
            timeout=15.0,
        )
    )

    instruction = GENIE_SYSTEM_PROMPT + memory_context

    genie_agent = LlmAgent(
        name="genie_agent",
        model=settings.GENIE_MODEL,
        description="Twiggy Genie AI food-ordering assistant.",
        instruction=instruction,
        tools=[toolset],
    )

    runner = Runner(
        agent=genie_agent,
        app_name="twiggy_genie",
        session_service=get_session_service(),
    )
    return runner, toolset
