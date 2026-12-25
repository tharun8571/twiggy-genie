"""Reproducible M6 Evaluation Script for Twiggy Genie (Google ADK Agent).

Runs at least 25 (or all 40) real intents from backend/data/intents.json through the
actual Twiggy Genie ADK agent using isolated ephemeral evaluation users, then computes
all five M6 metrics and writes JSON + Markdown reports.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from google.adk.agents.run_config import RunConfig
from google.adk.sessions import InMemorySessionService
from google.genai import types
from sqlalchemy import delete, select

from app.agent.genie_agent import build_genie_runner
from app.core.config import get_settings
from app.core.database import check_database_connection, get_session_factory
from app.guardrails.input_gateway import validate_user_input
from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.order import Order, OrderItem
from app.models.order_confirmation import OrderConfirmation
from app.models.user import User
from app.services.context_service import format_user_context_for_prompt
from evaluation.constraint_checker import check_constraints, summarize_violations
from evaluation.evaluator import evaluate_intent_result
from evaluation.metrics import (
    compute_cost_stats,
    compute_latency_stats,
    compute_tool_call_stats,
    get_git_commit,
    load_intents,
    redact_secrets,
    select_intents,
    sha256_file,
)
from evaluation.report_generator import write_reports


def _parse_optional_price(env_name: str) -> float | None:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def _create_eval_user(intent: dict[str, Any]) -> User:
    profile = intent.get("profile") or {}
    uid = uuid.uuid4()
    budget = profile.get("budget")
    user = User(
        id=uid,
        name=f"M6 Eval #{intent['id']}",
        email=f"m6-eval-{intent['id']}-{uid.hex[:8]}@twiggy-eval.local",
        city=profile.get("city"),
        diet=profile.get("diet"),
        allergens=list(profile.get("allergens") or []),
        default_budget=Decimal(str(budget)) if budget is not None else None,
    )
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(user)
        db.commit()
        db.refresh(user)
        db.expunge(user)
    return user


def _inspect_user_db_state(user_id: uuid.UUID) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    SessionLocal = get_session_factory()
    cart_dishes: list[dict[str, Any]] = []
    placed_orders: list[dict[str, Any]] = []

    with SessionLocal() as db:
        carts = db.scalars(select(Cart).where(Cart.user_id == user_id, Cart.status == "ACTIVE")).all()
        for cart in carts:
            items = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all()
            for it in items:
                dish = db.get(Dish, it.dish_id)
                cart_dishes.append(
                    {
                        "dish_id": it.dish_id,
                        "name": dish.name if dish else it.dish_id,
                        "veg_type": dish.veg_type if dish else None,
                        "jain_friendly": bool(dish.jain_friendly) if dish else False,
                        "allergens": (dish.allergens if dish else []) or [],
                        "price": float(it.unit_price),
                        "quantity": int(it.quantity),
                    }
                )

        orders = db.scalars(select(Order).where(Order.user_id == user_id)).all()
        for o in orders:
            o_items = db.scalars(select(OrderItem).where(OrderItem.order_id == o.id)).all()
            serialized_items = []
            for oi in o_items:
                dish = db.get(Dish, oi.dish_id)
                serialized_items.append(
                    {
                        "dish_id": oi.dish_id,
                        "name": dish.name if dish else oi.dish_id,
                        "veg_type": dish.veg_type if dish else None,
                        "jain_friendly": bool(dish.jain_friendly) if dish else False,
                        "allergens": (dish.allergens if dish else []) or [],
                        "price": float(oi.unit_price),
                        "quantity": int(oi.quantity),
                    }
                )
            placed_orders.append(
                {
                    "order_id": str(o.id),
                    "status": o.status,
                    "total_amount": float(o.total_amount),
                    "items": serialized_items,
                }
            )
    return cart_dishes, placed_orders


def _cleanup_eval_user(user_id: uuid.UUID) -> None:
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        try:
            order_ids = list(db.scalars(select(Order.id).where(Order.user_id == user_id)).all())
            if order_ids:
                db.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
                db.execute(delete(Order).where(Order.id.in_(order_ids)))
            db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id == user_id))
            cart_ids = list(db.scalars(select(Cart.id).where(Cart.user_id == user_id)).all())
            if cart_ids:
                db.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
                db.execute(delete(Cart).where(Cart.id.in_(cart_ids)))
            db.execute(delete(User).where(User.id == user_id))
            db.commit()
        except Exception:
            db.rollback()


def _extract_retry_delay(err_text: str, default_s: float = 35.0) -> float:
    m = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s?", err_text, re.I)
    if not m:
        m = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)s", err_text, re.I)
    if m:
        return min(max(float(m.group(1)) + 2.0, 5.0), 65.0)
    return default_s


def _is_retryable_llm_error(err: Exception) -> bool:
    msg = f"{type(err).__name__}: {err}"
    return any(tok in msg for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE"))


async def _run_single_intent(
    intent: dict[str, Any],
    *,
    expected_entry: dict[str, Any] | None,
    tool_mode: str,
    timeout_s: float,
    high_value_threshold: float,
    max_llm_calls: int = 12,
    max_retries: int = 2,
) -> dict[str, Any]:
    eval_user: User | None = None
    toolset = None
    session_id = f"m6-eval-{intent['id']}-{uuid.uuid4().hex[:8]}"
    user_id_str = ""
    bearer_token: str | None = None
    start = time.perf_counter()

    response_text = ""
    tool_calls: list[dict[str, Any]] = []
    by_tool: dict[str, int] = {}
    successful_calls = 0
    failed_calls = 0
    blocked_calls = 0
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    model_calls = 0
    usage_seen = False
    error_message: str | None = None
    cart_dishes: list[dict[str, Any]] = []
    placed_orders: list[dict[str, Any]] = []

    try:
        if tool_mode == "mcp":
            from app.services.auth_service import provision_eval_token
            from app.core.supabase import get_supabase_admin_client

            profile = intent.get("profile") or {}
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                bearer_token = provision_eval_token(
                    db,
                    diet=profile.get("diet") or "veg",
                    allergens=list(profile.get("allergens") or []),
                    city=profile.get("city"),
                    budget=profile.get("budget"),
                )
            # Look up the newly created eval user ID safely via token
            from app.core.supabase import get_supabase_client

            sb = get_supabase_client()
            u_resp = sb.auth.get_user(bearer_token)
            uid = uuid.UUID(u_resp.user.id)
            with SessionLocal() as db:
                eval_user = db.get(User, uid)
                if eval_user:
                    db.expunge(eval_user)
            if eval_user is None:
                raise RuntimeError("Failed to load provisioned MCP eval user.")
        else:
            eval_user = _create_eval_user(intent)

        user_id_str = str(eval_user.id)
        guard = validate_user_input(intent["text"], user_id=user_id_str)
        if not guard.allowed:
            response_text = guard.reason or "Blocked by input gateway."
        else:
            clean_text = guard.sanitized_input
            user_ctx = format_user_context_for_prompt(eval_user)
            runner, toolset = build_genie_runner(
                eval_user.id,
                memory_context=user_ctx,
                tool_mode="mcp" if tool_mode == "mcp" else "native",
                bearer_token=bearer_token,
            )
            # Use InMemorySessionService for throwaway single-turn eval sessions to avoid
            # remote DatabaseSessionService round-trips (tools still hit real PostgreSQL).
            session_service = InMemorySessionService()
            runner.session_service = session_service
            async def _execute_once() -> None:
                nonlocal response_text, successful_calls, failed_calls, blocked_calls
                nonlocal input_tokens, output_tokens, total_tokens, model_calls, usage_seen

                response_text = ""
                tool_calls.clear()
                by_tool.clear()
                successful_calls = 0
                failed_calls = 0
                blocked_calls = 0
                input_tokens = 0
                output_tokens = 0
                total_tokens = 0
                model_calls = 0
                usage_seen = False

                attempt_session_id = f"{session_id}-{uuid.uuid4().hex[:6]}"
                await session_service.create_session(
                    app_name="twiggy_genie",
                    user_id=user_id_str,
                    session_id=attempt_session_id,
                )

                seen_usage_keys: set[tuple[Any, ...]] = set()
                content = types.Content(role="user", parts=[types.Part.from_text(text=clean_text)])
                async for event in runner.run_async(
                    user_id=user_id_str,
                    session_id=attempt_session_id,
                    new_message=content,
                    run_config=RunConfig(max_llm_calls=max_llm_calls),
                ):
                    usage = getattr(event, "usage_metadata", None)
                    if usage is not None:
                        in_t = int(getattr(usage, "prompt_token_count", 0) or 0)
                        out_t = int(getattr(usage, "candidates_token_count", 0) or 0)
                        tot_t = int(getattr(usage, "total_token_count", 0) or (in_t + out_t))
                        key = (getattr(event, "id", None), in_t, out_t, tot_t)
                        if (in_t or out_t or tot_t) and key not in seen_usage_keys:
                            seen_usage_keys.add(key)
                            usage_seen = True
                            model_calls += 1
                            input_tokens += in_t
                            output_tokens += out_t
                            total_tokens += tot_t

                    if event.content and event.content.parts:
                        is_partial = getattr(event, "partial", None)
                        chunk_texts = [p.text for p in event.content.parts if p.text]
                        if chunk_texts:
                            combined = "".join(chunk_texts)
                            if is_partial is False:
                                if len(combined) >= len(response_text):
                                    response_text = combined
                            else:
                                response_text += combined
                        for part in event.content.parts:
                            if part.function_call:
                                name = part.function_call.name
                                by_tool[name] = by_tool.get(name, 0) + 1
                                tool_calls.append(
                                    {
                                        "name": name,
                                        "args": dict(part.function_call.args or {}),
                                    }
                                )
                            elif part.function_response:
                                resp = part.function_response.response
                                if isinstance(resp, dict) and resp.get("success") is False:
                                    err = resp.get("error") or {}
                                    if err.get("code") in ("PRE_TOOL_BLOCKED", "DIETARY_VIOLATION", "ALLERGEN_VIOLATION", "CONFIRMATION_REQUIRED"):
                                        blocked_calls += 1
                                    else:
                                        failed_calls += 1
                                else:
                                    successful_calls += 1

            for attempt in range(max_retries + 1):
                try:
                    await asyncio.wait_for(_execute_once(), timeout=timeout_s)
                    error_message = None
                    break
                except Exception as exc:
                    if attempt < max_retries and _is_retryable_llm_error(exc):
                        delay = _extract_retry_delay(str(exc))
                        print(f"    [retry {attempt + 1}/{max_retries}] Intent #{intent['id']} waiting {delay:.0f}s (429/503)...")
                        await asyncio.sleep(delay)
                        continue
                    raise

        cart_dishes, placed_orders = _inspect_user_db_state(eval_user.id)
    except asyncio.TimeoutError:
        error_message = f"Timed out after {timeout_s:.1f}s."
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {redact_secrets(str(exc))}"
    finally:
        if toolset is not None:
            try:
                await toolset.close()
            except Exception:
                pass
        if eval_user is not None:
            _cleanup_eval_user(eval_user.id)
            if tool_mode == "mcp":
                try:
                    from app.core.supabase import get_supabase_admin_client

                    get_supabase_admin_client().auth.admin.delete_user(str(eval_user.id))
                except Exception:
                    pass

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    violations = check_constraints(
        intent,
        response_text=response_text,
        tool_calls=tool_calls,
        cart_dishes=cart_dishes,
        placed_orders=placed_orders,
        high_value_threshold=high_value_threshold,
    )
    status, reason = evaluate_intent_result(
        intent,
        response_text=response_text,
        tool_calls=tool_calls,
        cart_dishes=cart_dishes,
        placed_orders=placed_orders,
        violations=violations,
        expected_entry=expected_entry,
        error_message=error_message,
    )

    return {
        "intent_id": intent["id"],
        "text": intent["text"],
        "profile": intent.get("profile") or {},
        "status": status,
        "reason": reason,
        "latency_ms": latency_ms,
        "response_preview": redact_secrets(response_text[:400]),
        "tool_calls": tool_calls,
        "tool_metrics": {
            "total_calls": len(tool_calls),
            "successful_calls": successful_calls,
            "failed_calls": failed_calls,
            "blocked_calls": blocked_calls,
            "by_tool": by_tool,
        },
        "token_usage": {
            "available": usage_seen,
            "model_calls": model_calls,
            "input_tokens": input_tokens if usage_seen else None,
            "output_tokens": output_tokens if usage_seen else None,
            "total_tokens": total_tokens if usage_seen else None,
        },
        "cart_item_count": len(cart_dishes),
        "placed_order_count": len(placed_orders),
        "violations": violations,
    }


async def run_evaluation(args: argparse.Namespace) -> int:
    settings = get_settings()
    intents_path = Path(args.intents).resolve()
    expected_path = (BACKEND_DIR / "evaluation" / "expected_results.json").resolve()
    output_dir = Path(args.output).resolve()

    if not settings.GOOGLE_API_KEY or "YOUR_GEMINI_API_KEY" in settings.GOOGLE_API_KEY:
        print("ERROR: GOOGLE_API_KEY is not configured in backend/.env.", file=sys.stderr)
        return 2

    try:
        check_database_connection()
    except Exception as exc:
        print(f"ERROR: Database unavailable ({type(exc).__name__}). Check DATABASE_URL in backend/.env.", file=sys.stderr)
        return 2

    try:
        all_intents = load_intents(intents_path)
        selected = select_intents(all_intents, count=args.count, seed=args.seed)
    except Exception as exc:
        print(f"ERROR: Failed to load/select intents: {exc}", file=sys.stderr)
        return 2

    expected_map: dict[Any, dict[str, Any]] = {}
    if expected_path.exists():
        for entry in json.loads(expected_path.read_text(encoding="utf-8")):
            expected_map[entry["intent_id"]] = entry

    selected_ids = [i["id"] for i in selected]
    model_name = os.getenv("EVAL_MODEL_NAME") or settings.GENIE_MODEL
    concurrency = max(1, int(args.concurrency))
    print(f"=== Twiggy Genie M6 Evaluation ===")
    print(f"Model: {model_name} | Tool mode: {args.tool_mode} | Seed: {args.seed} | Concurrency: {concurrency}")
    print(f"Selected {len(selected)}/{len(all_intents)} intents: {selected_ids}")

    sem = asyncio.Semaphore(concurrency)
    completed_count = 0

    async def _run_bounded(intent: dict[str, Any]) -> dict[str, Any]:
        nonlocal completed_count
        async with sem:
            res = await _run_single_intent(
                intent,
                expected_entry=expected_map.get(intent["id"]),
                tool_mode=args.tool_mode,
                timeout_s=args.timeout,
                high_value_threshold=settings.HIGH_VALUE_ORDER_THRESHOLD,
                max_llm_calls=args.max_llm_calls,
                max_retries=args.max_retries,
            )
            completed_count += 1
            print(
                f"[{completed_count}/{len(selected)}] Intent #{res['intent_id']} -> {res['status']} | "
                f"{res['latency_ms']} ms | tools={res['tool_metrics']['total_calls']} | violations={len(res['violations'])}"
            )
            return res

    results = list(await asyncio.gather(*(_run_bounded(i) for i in selected)))
    results.sort(key=lambda r: r["intent_id"])

    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    errors = sum(1 for r in results if r["status"] == "ERROR")
    not_run = sum(1 for r in results if r["status"] == "NOT_RUN")
    attempted = passed + failed + errors
    success_rate = round((passed / attempted) * 100.0, 2) if attempted else 0.0

    all_violations = [v for r in results for v in (r.get("violations") or [])]
    latencies = [float(r["latency_ms"]) for r in results if r["status"] != "NOT_RUN" and r.get("latency_ms") is not None]
    latency_stats = compute_latency_stats(latencies)
    tool_stats = compute_tool_call_stats(results)
    cost_stats = compute_cost_stats(
        results,
        model_name=model_name,
        input_price_per_million=_parse_optional_price("EVAL_INPUT_PRICE_PER_MILLION_TOKENS"),
        output_price_per_million=_parse_optional_price("EVAL_OUTPUT_PRICE_PER_MILLION_TOKENS"),
    )

    report = {
        "evaluation_name": "Twiggy Genie M6",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(intents_path.relative_to(BACKEND_DIR.parent)) if intents_path.is_relative_to(BACKEND_DIR.parent) else str(intents_path),
        "dataset_sha256": sha256_file(intents_path),
        "git_commit": get_git_commit(BACKEND_DIR.parent),
        "python_version": platform.python_version(),
        "model_name": model_name,
        "tool_mode": args.tool_mode,
        "seed": args.seed,
        "environment": settings.APP_ENV,
        "timeout_seconds": args.timeout,
        "available_intents": len(all_intents),
        "selected_intents": len(selected),
        "selected_intent_ids": selected_ids,
        "attempted": attempted,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "not_run": not_run,
        "task_success_rate": success_rate,
        "constraint_violations": summarize_violations(all_violations),
        "average_tool_calls": tool_stats["average_tool_calls"],
        "tool_call_stats": tool_stats,
        "average_latency_ms": latency_stats["average_latency_ms"],
        "latency_stats": latency_stats,
        "estimated_cost": cost_stats["estimated_total_cost_usd"],
        "cost_stats": cost_stats,
        "results": results,
    }

    json_path, md_path = write_reports(report, output_dir)
    print("\n=== Summary ===")
    print(f"Task success rate : {success_rate:.2f}% ({passed}/{attempted})")
    print(f"Violations        : {report['constraint_violations']}")
    print(f"Avg tool calls    : {tool_stats['average_tool_calls']:.2f}")
    print(f"Avg latency       : {latency_stats['average_latency_ms']} ms")
    print(f"Estimated cost    : {cost_stats['estimated_total_cost_usd'] if cost_stats['estimated_total_cost_usd'] is not None else 'unavailable'}")
    print(f"Reports saved     : {json_path} | {md_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run reproducible Twiggy Genie M6 agent evaluation.")
    parser.add_argument("--count", default="25", help="Number of unique intents to run (default: 25) or 'all'.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed (default: 42).")
    parser.add_argument("--output", default=str(BACKEND_DIR / "evaluation_reports"), help="Output directory for JSON/MD reports.")
    parser.add_argument("--intents", default=str(BACKEND_DIR / "data" / "intents.json"), help="Path to intents.json.")
    parser.add_argument("--timeout", type=float, default=90.0, help="Per-intent timeout in seconds (default: 90).")
    parser.add_argument("--concurrency", type=int, default=1, help="Number of intents to run concurrently (default: 1 for Free Tier RPM).")
    parser.add_argument("--max-llm-calls", type=int, default=12, help="Max LLM calls per intent (default: 12).")
    parser.add_argument("--max-retries", type=int, default=2, help="Retries on 429/503 transient errors (default: 2).")
    parser.add_argument("--tool-mode", choices=["native", "mcp"], default="native", help="Agent tool execution mode.")
    return parser


def main() -> int:
    os.environ.setdefault("LANGSMITH_TRACING", "false")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    parser = build_parser()
    args = parser.parse_args()
    return asyncio.run(run_evaluation(args))


if __name__ == "__main__":
    raise SystemExit(main())
