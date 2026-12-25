import secrets
import uuid
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.supabase import get_supabase_admin_client, get_supabase_client
from app.models.user import User


def register_user(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    city: str | None = None,
    address: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    default_budget: float | None = None,
) -> dict:
    """Register user in Supabase Auth and create linked application profile."""
    sb = get_supabase_client()
    try:
        res = sb.auth.sign_up({"email": email, "password": password})
    except Exception as exc:
        raise AppError(status_code=400, code="AUTH_SIGNUP_FAILED", message=str(exc)) from exc

    if not res.user:
        raise AppError(status_code=400, code="AUTH_SIGNUP_FAILED", message="Signup did not return a user.")

    user_uuid = uuid.UUID(res.user.id)
    user = db.get(User, user_uuid)
    if not user:
        user = User(
            id=user_uuid,
            name=name,
            email=email,
            city=city,
            address=address,
            diet=diet,
            allergens=allergens or [],
            default_budget=default_budget,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    session = res.session
    return {
        "access_token": session.access_token if session else None,
        "refresh_token": session.refresh_token if session else None,
        "token_type": "bearer" if session else None,
        "expires_in": session.expires_in if session else None,
        "email_confirmation_required": session is None,
        "user": user,
    }


def login_user(db: Session, *, email: str, password: str) -> dict:
    """Authenticate user via Supabase Auth and return tokens + profile."""
    sb = get_supabase_client()
    try:
        res = sb.auth.sign_in_with_password({"email": email, "password": password})
    except Exception as exc:
        raise AppError(status_code=401, code="INVALID_CREDENTIALS", message="Invalid email or password.") from exc

    if not res.user or not res.session:
        raise AppError(status_code=401, code="INVALID_CREDENTIALS", message="Authentication failed.")

    user = db.get(User, uuid.UUID(res.user.id))
    if not user:
        user = User(id=uuid.UUID(res.user.id), email=email, allergens=[])
        db.add(user)
        db.commit()
        db.refresh(user)

    return {
        "access_token": res.session.access_token,
        "refresh_token": res.session.refresh_token,
        "token_type": "bearer",
        "expires_in": res.session.expires_in,
        "user": user,
    }


def logout_user(access_token: str) -> dict:
    """Invalidate current Supabase session."""
    sb = get_supabase_client()
    try:
        sb.auth.sign_out()
    except Exception:
        pass
    return {"status": "logged_out"}


def send_password_reset(email: str) -> dict:
    """Send a Supabase password reset email using implicit flow (stateless)."""
    # Default supabase-py flow is PKCE, which stores code_verifier in throwaway memory.
    sb = get_supabase_client(flow_type="implicit")
    try:
        redirect_url = f"{get_settings().FRONTEND_BASE_URL.rstrip('/')}/reset-password"
        sb.auth.reset_password_for_email(email, {"redirect_to": redirect_url})
    except Exception as exc:
        raise AppError(status_code=400, code="PASSWORD_RESET_FAILED", message=str(exc)) from exc
    return {"status": "reset_email_sent", "email": email}


def update_user_password(
    access_token: str | None = None,
    new_password: str = "",
    token_hash: str | None = None,
) -> dict:
    """Update user password using a Supabase recovery access token or token_hash."""
    sb = get_supabase_client()
    admin = get_supabase_admin_client()
    try:
        user_id = None
        if access_token:
            user_resp = sb.auth.get_user(access_token)
            if user_resp and user_resp.user:
                user_id = user_resp.user.id
        elif token_hash:
            otp_resp = sb.auth.verify_otp({"token_hash": token_hash, "type": "recovery"})
            if otp_resp and otp_resp.user:
                user_id = otp_resp.user.id
        if not user_id:
            raise AppError(status_code=401, code="INVALID_TOKEN", message="Invalid or expired reset link.")
        admin.auth.admin.update_user_by_id(user_id, {"password": new_password})
        return {"status": "password_updated"}
    except AppError:
        raise
    except Exception as exc:
        raise AppError(status_code=400, code="PASSWORD_UPDATE_FAILED", message=str(exc)) from exc


def refresh_user_session(refresh_token: str) -> dict:
    """Refresh an expired Supabase access token using a refresh token."""
    sb = get_supabase_client()
    try:
        res = sb.auth.refresh_session(refresh_token)
    except Exception as exc:
        raise AppError(status_code=401, code="REFRESH_FAILED", message="Session expired. Please sign in again.") from exc
    if not res.session:
        raise AppError(status_code=401, code="REFRESH_FAILED", message="Session expired. Please sign in again.")
    return {
        "access_token": res.session.access_token,
        "refresh_token": res.session.refresh_token,
        "token_type": "bearer",
        "expires_in": res.session.expires_in,
    }


def provision_eval_token(
    db: Session,
    *,
    diet: str,
    allergens: list[str],
    city: str | None = None,
    budget: float | None = None,
) -> str:
    """Create a fresh evaluation user in Supabase Auth + users table and return a real access token."""
    admin = get_supabase_admin_client()
    anon = get_supabase_client()

    unique_email = f"eval-{uuid.uuid4().hex[:12]}@twiggy-eval.local"
    random_password = secrets.token_urlsafe(24)

    try:
        created = admin.auth.admin.create_user(
            {
                "email": unique_email,
                "password": random_password,
                "email_confirm": True,
            }
        )
    except Exception as exc:
        raise AppError(
            status_code=500,
            code="EVAL_USER_CREATION_FAILED",
            message=f"Failed to provision evaluation user: {type(exc).__name__}",
        ) from exc

    if not created.user:
        raise AppError(status_code=500, code="EVAL_USER_CREATION_FAILED", message="No user returned.")

    user_uuid = uuid.UUID(created.user.id)
    try:
        user = User(
            id=user_uuid,
            name="Eval User",
            email=unique_email,
            city=city,
            diet=diet,
            allergens=allergens,
            default_budget=budget,
        )
        db.add(user)
        db.commit()

        session_res = anon.auth.sign_in_with_password({"email": unique_email, "password": random_password})
        if not session_res.session or not session_res.session.access_token:
            raise RuntimeError("No access token returned for eval user.")
        return session_res.session.access_token
    except Exception as exc:
        db.rollback()
        try:
            admin.auth.admin.delete_user(str(user_uuid))
        except Exception:
            pass
        raise AppError(
            status_code=500,
            code="EVAL_TOKEN_FAILED",
            message=f"Failed to issue evaluation token: {type(exc).__name__}",
        ) from exc
