import uuid
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.supabase import get_supabase_client
from app.models.user import User


def get_bearer_token(authorization: str | None = Header(default=None)) -> str:
    """Extract Bearer token from Authorization header."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError(status_code=401, code="MISSING_TOKEN", message="Missing or invalid Authorization header.")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise AppError(status_code=401, code="MISSING_TOKEN", message="Empty Bearer token.")
    return token


def get_current_user(
    token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> User:
    """Validate Supabase access token and return the linked application User."""
    sb = get_supabase_client()
    try:
        user_resp = sb.auth.get_user(token)
    except Exception as exc:
        raise AppError(status_code=401, code="INVALID_TOKEN", message="Invalid or expired access token.") from exc

    if not user_resp or not user_resp.user:
        raise AppError(status_code=401, code="INVALID_TOKEN", message="Invalid or expired access token.")

    user_uuid = uuid.UUID(user_resp.user.id)
    user = db.get(User, user_uuid)
    if not user:
        user = User(id=user_uuid, email=user_resp.user.email or f"{user_uuid}@unknown.local", allergens=[])
        db.add(user)
        db.commit()
        db.refresh(user)
    return user
