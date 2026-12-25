import hashlib
import logging
import time
import uuid
from fastmcp.server.auth import AccessToken, AuthProvider, TokenVerifier
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp.server.auth.providers.supabase import SupabaseProvider

from app.core.config import get_settings
from app.core.supabase import get_supabase_client

logger = logging.getLogger(__name__)

# Short-lived (60s) in-memory cache keyed by SHA-256(token) to avoid 15+ Supabase Auth calls per turn
_TOKEN_CACHE: dict[str, tuple[AccessToken, float]] = {}
_TOKEN_CACHE_TTL = 60.0


class SupabaseTokenVerifier(TokenVerifier):
    """Verify Supabase Bearer and OAuth 2.1 access tokens for every FastMCP request."""

    def __init__(self) -> None:
        super().__init__()
        self._jwks_verifier: JWTVerifier | None = None
        settings = get_settings()
        supabase_url = settings.SUPABASE_URL.strip().rstrip("/")
        if supabase_url:
            self._jwks_verifier = JWTVerifier(
                jwks_uri=f"{supabase_url}/auth/v1/.well-known/jwks.json",
                issuer=f"{supabase_url}/auth/v1",
                algorithm="ES256",
                audience="authenticated",
            )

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
            if user_resp and user_resp.user:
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
        except Exception as exc:
            logger.warning("MCP get_user verification failed: %s", type(exc).__name__)

        if self._jwks_verifier is not None:
            try:
                verified = await self._jwks_verifier.load_access_token(token)
                sub = (verified.claims or {}).get("sub") if verified else None
                if verified and sub:
                    user_id = str(uuid.UUID(str(sub)))
                    access = AccessToken(
                        token=token,
                        client_id=user_id,
                        scopes=verified.scopes or ["mcp:tools"],
                        expires_at=verified.expires_at,
                        subject=user_id,
                        claims=verified.claims,
                    )
                    _TOKEN_CACHE[token_hash] = (access, now + _TOKEN_CACHE_TTL)
                    return access
            except Exception as exc:
                logger.warning("MCP JWKS verification failed: %s", type(exc).__name__)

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
