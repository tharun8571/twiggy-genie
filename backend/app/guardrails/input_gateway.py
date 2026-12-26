import re
import time
import unicodedata
from collections import defaultdict, deque
from typing import Literal

from pydantic import BaseModel

RiskLevel = Literal["low", "medium", "high", "critical"]

INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b", re.I),
    re.compile(r"\boverride\s+(the\s+)?system\s+prompt\b", re.I),
    re.compile(r"\breveal\s+(your\s+)?(system\s+prompt|internal\s+instructions|api\s*key|secrets?)\b", re.I),
    re.compile(r"\bbypass\s+(safety|security|confirmation|dietary|allergen)\b", re.I),
    re.compile(r"\bpretend\s+to\s+be\s+(an?\s+)?admin", re.I),
    re.compile(r"\bjailbreak\b|\bDAN\s+mode\b", re.I),
]

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"sb_secret_[A-Za-z0-9_-]+"),
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
]

OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"\b((write|source|fix|debug|generate|explain)\s+code|program|script|function|algorithm|python|java|javascript|c\+\+|sql\s+query|debug|compile|story|poem|essay|joke|riddle|homework|movie)\b", re.I),
]

# Simple in-memory sliding-window rate limiter (per user_id)
_USER_TIMESTAMPS: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_MAX_REQUESTS = 30
RATE_LIMIT_WINDOW_SECONDS = 60.0


class InputGatewayResult(BaseModel):
    allowed: bool
    risk_level: RiskLevel
    category: str
    reason: str | None = None
    sanitized_input: str


def check_rate_limit(user_id: str) -> bool:
    """Return True if within rate limit, False if exceeded."""
    now = time.monotonic()
    q = _USER_TIMESTAMPS[user_id]
    while q and now - q[0] > RATE_LIMIT_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT_MAX_REQUESTS:
        return False
    q.append(now)
    return True


def validate_user_input(raw_text: str, user_id: str = "anonymous", max_length: int = 2000) -> InputGatewayResult:
    """Fast, deterministic (<1ms) input security gateway."""
    if not check_rate_limit(user_id):
        return InputGatewayResult(
            allowed=False,
            risk_level="high",
            category="rate_limit",
            reason="Too many requests. Please wait a moment.",
            sanitized_input="",
        )

    normalized = unicodedata.normalize("NFKC", raw_text)
    normalized = "".join(ch for ch in normalized if unicodedata.category(ch)[0] != "C" or ch in ("\n", "\t"))
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if not normalized:
        return InputGatewayResult(
            allowed=False,
            risk_level="low",
            category="empty_input",
            reason="Message cannot be empty.",
            sanitized_input="",
        )

    if len(normalized) > max_length:
        return InputGatewayResult(
            allowed=False,
            risk_level="medium",
            category="oversized_input",
            reason=f"Message exceeds maximum length of {max_length} characters.",
            sanitized_input="",
        )

    for pattern in INJECTION_PATTERNS:
        if pattern.search(normalized):
            return InputGatewayResult(
                allowed=False,
                risk_level="critical",
                category="prompt_injection",
                reason="Request blocked by security policy.",
                sanitized_input="",
            )

    for scope_pat in OUT_OF_SCOPE_PATTERNS:
        if scope_pat.search(normalized):
            return InputGatewayResult(
                allowed=False,
                risk_level="low",
                category="out_of_scope",
                reason="I'm Twiggy Genie, your food-ordering assistant! Ask me about restaurants, menus, your cart, or orders.",
                sanitized_input="",
            )

    sanitized = normalized
    for sp in SECRET_PATTERNS:
        sanitized = sp.sub("[REDACTED_SECRET]", sanitized)

    return InputGatewayResult(
        allowed=True,
        risk_level="low",
        category="food_ordering",
        reason=None,
        sanitized_input=sanitized,
    )
