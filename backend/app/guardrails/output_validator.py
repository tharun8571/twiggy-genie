import re
from typing import Literal
from pydantic import BaseModel

OutputDecision = Literal["ALLOW", "REWRITE", "BLOCK", "FALLBACK"]

_OUTPUT_SECRET_PATTERNS = [
    re.compile(r"sb_secret_[A-Za-z0-9_-]+"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"postgresql\+?(?:psycopg|asyncpg)?://[^\s]+"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]

_LEAKAGE_PATTERNS = [
    re.compile(r"GENIE_SYSTEM_PROMPT|Strict Rules:\s*1\.\s*Always use your MCP tools", re.I),
    re.compile(r"SUPABASE_SERVICE_ROLE_KEY|CLOUDINARY_API_SECRET", re.I),
]

_UNSAFE_HTML_PATTERNS = [
    re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.I | re.S),
    re.compile(r"javascript\s*:", re.I),
]

SAFE_FALLBACK_MESSAGE = "I couldn't safely complete that response. Would you like me to search restaurants or check your cart?"


class OutputGuardResult(BaseModel):
    decision: OutputDecision
    sanitized_text: str
    reason: str | None = None


def redact_sensitive_output(text: str) -> str:
    """Ensure no backend credentials or tokens leak in assistant responses."""
    cleaned = text
    for pattern in _OUTPUT_SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


class PostGenerationOutputGuard:
    """Centralized, deterministic (<1ms) post-generation output security gateway."""

    @staticmethod
    def validate(text: str, max_length: int = 8000) -> OutputGuardResult:
        if not text or not text.strip():
            return OutputGuardResult(
                decision="FALLBACK",
                sanitized_text=SAFE_FALLBACK_MESSAGE,
                reason="Empty response.",
            )

        for pattern in _LEAKAGE_PATTERNS:
            if pattern.search(text):
                return OutputGuardResult(
                    decision="BLOCK",
                    sanitized_text=SAFE_FALLBACK_MESSAGE,
                    reason="Internal instruction or credential name leakage detected.",
                )

        cleaned = redact_sensitive_output(text)
        rewritten = cleaned != text

        for html_pat in _UNSAFE_HTML_PATTERNS:
            if html_pat.search(cleaned):
                cleaned = html_pat.sub("", cleaned)
                rewritten = True

        if len(cleaned) > max_length:
            cleaned = cleaned[:max_length].rstrip() + "..."
            rewritten = True

        return OutputGuardResult(
            decision="REWRITE" if rewritten else "ALLOW",
            sanitized_text=cleaned,
            reason="Sanitized output." if rewritten else None,
        )
