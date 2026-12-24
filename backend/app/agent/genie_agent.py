import os
from typing import Any
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from app.agent.prompts import GENIE_SYSTEM_PROMPT
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.guardrails.input_gateway import validate_user_input
from app.guardrails.output_validator import PostGenerationOutputGuard, redact_sensitive_output
from app.guardrails.tool_gateway import evaluate_tool_call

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


def _before_model_guard(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> LlmResponse | None:
    """Validate the latest user message inside ADK before sending to Gemini."""
    if llm_request.contents:
        last = llm_request.contents[-1]
        if last.role == "user" and last.parts:
            text = " ".join(p.text for p in last.parts if p.text)
            if text:
                res = validate_user_input(text, user_id=callback_context.user_id or "adk")
                if not res.allowed:
                    return LlmResponse(
                        content=types.Content(
                            role="model",
                            parts=[types.Part.from_text(text=res.reason or "Request blocked by security policy.")],
                        )
                    )
    return None


def _after_model_guard(
    _callback_context: CallbackContext, llm_response: LlmResponse
) -> LlmResponse | None:
    """Validate and sanitize Gemini's response inside ADK."""
    if llm_response.content and llm_response.content.parts:
        for part in llm_response.content.parts:
            if part.text:
                guard = PostGenerationOutputGuard.validate(part.text)
                if guard.decision != "ALLOW":
                    part.text = guard.sanitized_text
    return None


def _before_tool_guard(
    tool: BaseTool, args: dict[str, Any], _tool_context: ToolContext
) -> dict[str, Any] | None:
    """Intercept every ADK tool call before MCP dispatch."""
    decision = evaluate_tool_call(tool.name, args or {})
    if decision.decision != "ALLOW":
        return {"success": False, "error": {"code": "PRE_TOOL_BLOCKED", "message": decision.reason}}
    return None


def _after_tool_guard(
    _tool: BaseTool, _args: dict[str, Any], _tool_context: ToolContext, tool_response: dict[str, Any]
) -> dict[str, Any] | None:
    """Redact any sensitive tokens from tool responses before returning to Gemini."""
    if isinstance(tool_response, dict):
        return {
            k: redact_sensitive_output(v) if isinstance(v, str) else v
            for k, v in tool_response.items()
        }
    return None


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
        before_model_callback=_before_model_guard,
        after_model_callback=_after_model_guard,
        before_tool_callback=_before_tool_guard,
        after_tool_callback=_after_tool_guard,
    )

    runner = Runner(
        agent=genie_agent,
        app_name="twiggy_genie",
        session_service=get_session_service(),
    )
    return runner, toolset
