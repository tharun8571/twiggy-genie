import hashlib
import json
import random
import re
import statistics
import subprocess
from pathlib import Path
from typing import Any

_SECRET_REDACT_PATTERNS = [
    re.compile(r"sb_secret_[A-Za-z0-9_-]+"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"lsv2_[A-Za-z0-9_-]+"),
    re.compile(r"AQ\.[A-Za-z0-9_-]{16,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"postgresql\+?(?:psycopg|asyncpg)?://[^\s\"']+"),
    re.compile(r"rediss?://[^\s\"']+"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]


def redact_secrets(value: str) -> str:
    """Redact credentials, API keys, JWTs, and connection URLs from report text."""
    if not value:
        return value
    cleaned = value
    for pat in _SECRET_REDACT_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_git_commit(cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(cwd) if cwd else None,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        return out or None
    except Exception:
        return None


def load_intents(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Intent dataset not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Intent dataset must be a non-empty JSON list.")
    seen_ids: set[Any] = set()
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"Intent at index {idx} must be a JSON object.")
        for field in ("id", "profile", "text", "expect"):
            if field not in item:
                raise ValueError(f"Intent at index {idx} missing required field '{field}'.")
        if item["id"] in seen_ids:
            raise ValueError(f"Duplicate intent id '{item['id']}' in dataset.")
        seen_ids.add(item["id"])
    return data


def select_intents(
    intents: list[dict[str, Any]],
    count: str | int = 25,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Deterministically select unique intents without duplicates."""
    if isinstance(count, str) and count.strip().lower() == "all":
        selected = list(intents)
        return sorted(selected, key=lambda x: x["id"])

    n = int(count)
    if n < 1:
        raise ValueError("--count must be a positive integer or 'all'.")
    if n > len(intents):
        raise ValueError(f"Requested {n} intents, but dataset only has {len(intents)}.")

    rng = random.Random(seed)
    chosen = rng.sample(intents, n)
    return sorted(chosen, key=lambda x: x["id"])


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return round(values[0], 2)
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return round(ordered[f], 2)
    d = k - f
    return round(ordered[f] + (ordered[c] - ordered[f]) * d, 2)


def compute_latency_stats(latencies_ms: list[float]) -> dict[str, float | None]:
    if not latencies_ms:
        return {
            "average_latency_ms": None,
            "min_latency_ms": None,
            "max_latency_ms": None,
            "median_latency_ms": None,
            "p95_latency_ms": None,
        }
    return {
        "average_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
        "min_latency_ms": round(min(latencies_ms), 2),
        "max_latency_ms": round(max(latencies_ms), 2),
        "median_latency_ms": round(statistics.median(latencies_ms), 2),
        "p95_latency_ms": percentile(latencies_ms, 95.0) if len(latencies_ms) >= 5 else None,
    }


def compute_tool_call_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    executed = [r for r in results if r.get("status") != "NOT_RUN"]
    total_calls = 0
    total_succeeded = 0
    total_failed = 0
    total_blocked = 0
    by_tool: dict[str, int] = {}

    for r in executed:
        tc = r.get("tool_metrics") or {}
        calls = int(tc.get("total_calls", len(r.get("tool_calls") or [])))
        total_calls += calls
        total_succeeded += int(tc.get("successful_calls", 0))
        total_failed += int(tc.get("failed_calls", 0))
        total_blocked += int(tc.get("blocked_calls", 0))
        for name, cnt in (tc.get("by_tool") or {}).items():
            by_tool[name] = by_tool.get(name, 0) + int(cnt)

    avg = round(total_calls / len(executed), 2) if executed else 0.0
    return {
        "executed_intents": len(executed),
        "total_tool_calls": total_calls,
        "average_tool_calls": avg,
        "successful_calls": total_succeeded,
        "failed_calls": total_failed,
        "blocked_calls": total_blocked,
        "by_tool": dict(sorted(by_tool.items())),
    }


def compute_cost_stats(
    results: list[dict[str, Any]],
    *,
    model_name: str,
    input_price_per_million: float | None,
    output_price_per_million: float | None,
) -> dict[str, Any]:
    executed = [r for r in results if r.get("status") != "NOT_RUN"]
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    model_calls = 0
    covered = 0

    for r in executed:
        usage = r.get("token_usage") or {}
        has_usage = usage.get("available") is True
        if has_usage:
            covered += 1
            input_tokens += int(usage.get("input_tokens") or 0)
            output_tokens += int(usage.get("output_tokens") or 0)
            total_tokens += int(usage.get("total_tokens") or (int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)))
        model_calls += int(usage.get("model_calls") or 0)

    usage_available = covered > 0
    complete_coverage = executed and covered == len(executed)
    pricing_available = (
        input_price_per_million is not None
        and output_price_per_million is not None
        and input_price_per_million >= 0
        and output_price_per_million >= 0
    )

    if not usage_available or not pricing_available:
        reason = (
            "Token usage metadata unavailable from model responses."
            if not usage_available
            else "Pricing env vars (EVAL_INPUT_PRICE_PER_MILLION_TOKENS / EVAL_OUTPUT_PRICE_PER_MILLION_TOKENS) not configured."
        )
        return {
            "model_name": model_name,
            "model_calls": model_calls,
            "intents_with_token_usage": covered,
            "total_executed_intents": len(executed),
            "incomplete_coverage": bool(executed and covered < len(executed)),
            "input_tokens": input_tokens if usage_available else None,
            "output_tokens": output_tokens if usage_available else None,
            "total_tokens": total_tokens if usage_available else None,
            "input_cost_usd": None,
            "output_cost_usd": None,
            "estimated_total_cost_usd": None,
            "status": "unavailable",
            "reason": reason,
        }

    in_cost = (input_tokens / 1_000_000.0) * float(input_price_per_million)
    out_cost = (output_tokens / 1_000_000.0) * float(output_price_per_million)
    return {
        "model_name": model_name,
        "model_calls": model_calls,
        "intents_with_token_usage": covered,
        "total_executed_intents": len(executed),
        "incomplete_coverage": not complete_coverage,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "input_cost_usd": round(in_cost, 6),
        "output_cost_usd": round(out_cost, 6),
        "estimated_total_cost_usd": round(in_cost + out_cost, 6),
        "status": "estimated" if complete_coverage else "estimated_partial",
        "reason": None if complete_coverage else f"Token usage captured for {covered}/{len(executed)} intents.",
    }
