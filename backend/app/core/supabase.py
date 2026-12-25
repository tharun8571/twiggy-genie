from supabase import Client, ClientOptions, create_client

from app.core.config import get_settings
from app.core.exceptions import AppError


def get_supabase_client(flow_type: str | None = None) -> Client:
    """Return a Supabase client configured with the anon key for user auth flows."""
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise AppError(
            status_code=503,
            code="SUPABASE_AUTH_NOT_CONFIGURED",
            message="SUPABASE_URL and SUPABASE_ANON_KEY must be configured.",
        )
    if flow_type:
        return create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_ANON_KEY,
            options=ClientOptions(flow_type=flow_type),
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)


def get_supabase_admin_client() -> Client:
    """Return a Supabase client with service-role key for server-side eval user provisioning."""
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise AppError(
            status_code=503,
            code="SUPABASE_ADMIN_NOT_CONFIGURED",
            message="SUPABASE_SERVICE_ROLE_KEY must be configured for evaluation provisioning.",
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
