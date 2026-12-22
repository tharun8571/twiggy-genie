import uuid
from fastmcp.server.dependencies import get_access_token
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.user import User


def get_authenticated_mcp_user(db: Session) -> User:
    """Resolve the authenticated Supabase user from FastMCP's request context."""
    access_token = get_access_token()
    if not access_token or not access_token.client_id:
        raise AppError(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Valid Supabase Bearer token is required.",
        )
    user_uuid = uuid.UUID(access_token.client_id)
    user = db.get(User, user_uuid)
    if not user:
        raise AppError(
            status_code=401,
            code="USER_PROFILE_NOT_FOUND",
            message="Authenticated user profile not found.",
        )
    return user
