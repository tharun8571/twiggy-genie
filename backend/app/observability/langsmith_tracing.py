import os
from app.core.config import get_settings

_INITIALIZED = False


def init_langsmith() -> bool:
    """
    Initialize LangSmith Google ADK tracing once at startup.
    Returns True if enabled and initialized, False otherwise.
    Never raises so ordering/chat continue even if LangSmith is disabled or unavailable.
    """
    global _INITIALIZED
    if _INITIALIZED:
        return True

    settings = get_settings()
    if not settings.LANGSMITH_ENABLED or not settings.LANGSMITH_API_KEY or "YOUR_LANGSMITH_API_KEY" in settings.LANGSMITH_API_KEY:
        return False

    try:
        os.environ["LANGSMITH_TRACING"] = "true" if settings.LANGSMITH_TRACING else "false"
        os.environ["LANGSMITH_API_KEY"] = settings.LANGSMITH_API_KEY
        os.environ["LANGSMITH_ENDPOINT"] = settings.LANGSMITH_ENDPOINT
        os.environ["LANGSMITH_PROJECT"] = settings.LANGSMITH_PROJECT

        from langsmith.integrations.google_adk import configure_google_adk

        configure_google_adk(
            name=settings.LANGSMITH_AGENT_ID,
            metadata={
                "application": "twiggy-genie",
                "environment": settings.LANGSMITH_AGENT_ENVIRONMENT,
                "agent_framework": "google-adk",
                "llm_provider": "google",
                "tool_protocol": "mcp",
            },
            tags=["twiggy-genie", "google-adk", "gemini", "fastmcp"],
        )
        _INITIALIZED = True
        return True
    except Exception:
        return False
