import re
from typing import Literal
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.api.dependencies import get_bearer_token, get_current_user
from app.core.config import get_settings
from app.models.user import User

router = APIRouter(prefix="/oauth", tags=["oauth"])

_AUTH_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,128}$")


class ConsentRequest(BaseModel):
    action: Literal["approve", "deny"]


def _validate_authorization_id(authorization_id: str) -> str:
    if not _AUTH_ID_RE.match(authorization_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid authorization_id format.",
        )
    return authorization_id


def _supabase_oauth_headers(token: str) -> tuple[str, dict[str, str]]:
    settings = get_settings()
    supabase_url = settings.SUPABASE_URL.strip().rstrip("/")
    anon_key = settings.SUPABASE_ANON_KEY.strip()
    if not supabase_url or not anon_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase OAuth configuration is missing.",
        )
    headers = {
        "apikey": anon_key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    return supabase_url, headers


def _is_safe_redirect(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


@router.get("/authorizations/{authorization_id}")
async def get_authorization_details(
    authorization_id: str,
    token: str = Depends(get_bearer_token),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Proxy Supabase OAuth 2.1 authorization request details for the consent UI."""
    safe_id = _validate_authorization_id(authorization_id)
    supabase_url, headers = _supabase_oauth_headers(token)
    url = f"{supabase_url}/auth/v1/oauth/authorizations/{safe_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to reach Supabase OAuth server: {type(exc).__name__}",
        ) from exc

    try:
        data = resp.json()
    except ValueError:
        data = {"msg": resp.text}

    if resp.status_code >= 400:
        msg = data.get("msg") or data.get("error_description") or data.get("error") or "OAuth request failed."
        raise HTTPException(status_code=resp.status_code, detail=msg)

    redirect_url = data.get("redirect_url") or data.get("redirect_uri")
    if redirect_url and not _is_safe_redirect(redirect_url):
        data.pop("redirect_url", None)
    data["user_email"] = current_user.email
    return data


@router.post("/authorizations/{authorization_id}/consent")
async def submit_authorization_consent(
    authorization_id: str,
    payload: ConsentRequest,
    token: str = Depends(get_bearer_token),
    _current_user: User = Depends(get_current_user),
) -> dict:
    """Approve or deny a pending Supabase OAuth 2.1 authorization request."""
    safe_id = _validate_authorization_id(authorization_id)
    supabase_url, headers = _supabase_oauth_headers(token)
    url = f"{supabase_url}/auth/v1/oauth/authorizations/{safe_id}/consent"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers, json={"action": payload.action})
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to reach Supabase OAuth server: {type(exc).__name__}",
        ) from exc

    try:
        data = resp.json()
    except ValueError:
        data = {"msg": resp.text}

    if resp.status_code >= 400:
        msg = data.get("msg") or data.get("error_description") or data.get("error") or "OAuth consent failed."
        raise HTTPException(status_code=resp.status_code, detail=msg)

    redirect_url = data.get("redirect_url")
    if redirect_url and not _is_safe_redirect(redirect_url):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid redirect URL.",
        )
    return {"redirect_url": redirect_url, "action": payload.action}
