import uuid
from fastmcp.server.auth import AccessToken, TokenVerifier

from app.core.supabase import get_supabase_client


class SupabaseTokenVerifier(TokenVerifier):
    """Verify Supabase Bearer access tokens for every FastMCP request."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token:
            return None
        try:
            sb = get_supabase_client()
            user_resp = sb.auth.get_user(token)
            if not user_resp or not user_resp.user:
                return None
            user_id = str(uuid.UUID(user_resp.user.id))
            return AccessToken(
                token=token,
                client_id=user_id,
                scopes=["mcp:tools"],
                claims={
                    "sub": user_id,
                    "email": user_resp.user.email or "",
                },
            )
        except Exception:
            return None
