import hashlib
import time
import uuid
from fastmcp.server.auth import AccessToken, AuthProvider, TokenVerifier
from fastmcp.server.auth.providers.supabase import SupabaseProvider

from app.core.config import get_settings
from app.core.supabase import get_supabase_client

# Short-lived (60s) in-memory cache keyed by SHA-256(token) to avoid 15+ Supabase Auth calls per turn
_TOKEN_CACHE: dict[str, tuple[AccessToken, float]] = {}
_TOKEN_CACHE_TTL = 60.0


class SupabaseTokenVerifier(TokenVerifier):
    """Verify Supabase Bearer access tokens for every FastMCP request."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = time.monotonic()
        cached = _TOKEN_CACHE.get(token_hash)
        if cached and cached[1] > now:
            return cached[0]

        try:
            sb = get_supabase_client()
            user_resp = sb.auth.get_user(token)
            if not user_resp or not user_resp.user:
                return None
            user_id = str(uuid.UUID(user_resp.user.id))
            access = AccessToken(
                token=token,
                client_id=user_id,
                scopes=["mcp:tools"],
                claims={
                    "sub": user_id,
                    "email": user_resp.user.email or "",
                },
            )
            _TOKEN_CACHE[token_hash] = (access, now + _TOKEN_CACHE_TTL)
            return access
        except Exception:
            return None


def build_mcp_auth_provider() -> AuthProvider:
    """Return Supabase OAuth 2.1 metadata provider wrapping SupabaseTokenVerifier.

    Existing Bearer tokens (/api/eval/token and /api/v1/auth/login) continue to
    verify identically via SupabaseTokenVerifier while OAuth-capable MCP clients
    (Claude Desktop, ChatGPT, MCP Inspector) can discover Supabase OAuth 2.1.
    """
    verifier = SupabaseTokenVerifier()
    settings = get_settings()
    base_url = settings.mcp_public_base_url()
    supabase_url = settings.SUPABASE_URL.strip().rstrip("/")
    if settings.MCP_OAUTH_ENABLED and supabase_url and base_url.startswith(("http://", "https://")):
        return SupabaseProvider(
            project_url=supabase_url,
            base_url=base_url,
            token_verifier=verifier,
            scopes_supported=["openid", "email", "profile"],
            resource_name="Twiggy Genie MCP",
        )
    return verifier
