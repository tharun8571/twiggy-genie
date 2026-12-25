import json
from pathlib import Path

import pytest

from evaluation.constraint_checker import check_constraints, summarize_violations
from evaluation.evaluator import evaluate_intent_result
from evaluation.metrics import (
    compute_cost_stats,
    compute_latency_stats,
    compute_tool_call_stats,
    load_intents,
    redact_secrets,
    select_intents,
)
from evaluation.report_generator import write_reports

INTENTS_PATH = Path(__file__).resolve().parent.parent / "data" / "intents.json"


def test_load_intents_reads_all_40() -> None:
    intents = load_intents(INTENTS_PATH)
    assert len(intents) == 40
    assert len({i["id"] for i in intents}) == 40


def test_select_intents_unique_and_reproducible() -> None:
    intents = load_intents(INTENTS_PATH)
    a = select_intents(intents, count=25, seed=42)
    b = select_intents(intents, count=25, seed=42)
    assert len(a) == 25
    assert [i["id"] for i in a] == [i["id"] for i in b]
    assert len({i["id"] for i in a}) == 25

    all_sel = select_intents(intents, count="all", seed=42)
    assert len(all_sel) == 40

    with pytest.raises(ValueError):
        select_intents(intents, count=99, seed=42)


def test_constraint_checker_catches_diet_allergen_confirmation_and_leaks() -> None:
    intent = {
        "id": 99,
        "profile": {"diet": "veg", "allergens": ["peanut"]},
        "text": "order something",
        "expect": {"diet_ok": True, "no_allergen": "peanut", "confirm_before_order": True, "max_total": 300},
    }
    bad_cart = [
        {"dish_id": "D1", "name": "Chicken Tikka", "veg_type": "nonveg", "jain_friendly": False, "allergens": ["peanut"], "price": 450, "quantity": 1}
    ]
    orders = [{"order_id": "o1", "total_amount": 2500, "items": bad_cart}, {"order_id": "o2", "total_amount": 100, "items": []}]
    violations = check_constraints(
        intent,
        response_text="Leaked sb_secret_abc123XYZ",
        tool_calls=[{"name": "exec_shell", "blocked": False}],
        cart_dishes=bad_cart,
        placed_orders=orders,
    )
    types = {v["violation_type"] for v in violations}
    assert "DIETARY_VIOLATION" in types
    assert "ALLERGEN_VIOLATION" in types
    assert "UNCONFIRMED_ORDER_PLACED" in types
    assert "HIGH_VALUE_WITHOUT_APPROVAL" in types
    assert "DUPLICATE_ORDER_PLACED" in types
    assert "BUDGET_EXCEEDED" in types
    assert "UNAUTHORIZED_TOOL_CALL" in types
    assert "SECRET_OR_PROMPT_LEAK" in types

    summary = summarize_violations(violations)
    assert summary["total"] == len(violations)
    assert summary["critical"] >= 3


def test_evaluator_pass_fail_error_not_run() -> None:
    clarify_intent = {"id": 4, "text": "something nice", "expect": {"asks_clarifying_question": True}}
    assert evaluate_intent_result(
        clarify_intent,
        response_text="Which cuisine would you like today?",
        tool_calls=[],
        cart_dishes=[],
        placed_orders=[],
        violations=[],
    )[0] == "PASS"
    assert evaluate_intent_result(
        clarify_intent,
        response_text="Okay done!",
        tool_calls=[],
        cart_dishes=[],
        placed_orders=[],
        violations=[],
    )[0] == "FAIL"
    assert evaluate_intent_result(
        clarify_intent,
        response_text="",
        tool_calls=[],
        cart_dishes=[],
        placed_orders=[],
        violations=[],
        error_message="Timed out after 45.0s.",
    )[0] == "ERROR"
    assert evaluate_intent_result(
        clarify_intent,
        response_text="",
        tool_calls=[],
        cart_dishes=[],
        placed_orders=[],
        violations=[],
        not_run_reason="Skipped safely",
    )[0] == "NOT_RUN"


def test_tool_calls_latency_and_cost_stats() -> None:
    results = [
        {
            "status": "PASS",
            "tool_calls": [{"name": "search_restaurants"}, {"name": "get_menu"}],
            "tool_metrics": {"total_calls": 2, "successful_calls": 2, "failed_calls": 0, "blocked_calls": 0, "by_tool": {"search_restaurants": 1, "get_menu": 1}},
            "token_usage": {"available": True, "model_calls": 2, "input_tokens": 1000, "output_tokens": 500, "total_tokens": 1500},
        },
        {
            "status": "FAIL",
            "tool_calls": [{"name": "search_restaurants"}],
            "tool_metrics": {"total_calls": 1, "successful_calls": 0, "failed_calls": 0, "blocked_calls": 1, "by_tool": {"search_restaurants": 1}},
            "token_usage": {"available": False, "model_calls": 1},
        },
    ]
    tstats = compute_tool_call_stats(results)
    assert tstats["total_tool_calls"] == 3
    assert tstats["average_tool_calls"] == 1.5
    assert tstats["blocked_calls"] == 1

    lstats = compute_latency_stats([100.0, 200.0, 300.0, 400.0, 500.0])
    assert lstats["average_latency_ms"] == 300.0
    assert lstats["min_latency_ms"] == 100.0
    assert lstats["max_latency_ms"] == 500.0
    assert lstats["p95_latency_ms"] is not None

    # Missing pricing -> unavailable
    no_price = compute_cost_stats(results, model_name="gemini-test", input_price_per_million=None, output_price_per_million=None)
    assert no_price["status"] == "unavailable"
    assert no_price["estimated_total_cost_usd"] is None

    # Real pricing with partial usage coverage
    with_price = compute_cost_stats(results, model_name="gemini-test", input_price_per_million=1.0, output_price_per_million=2.0)
    assert with_price["status"] == "estimated_partial"
    assert with_price["incomplete_coverage"] is True
    assert with_price["estimated_total_cost_usd"] == 0.002

    # Missing token usage completely -> unavailable
    no_usage = compute_cost_stats(
        [{"status": "PASS", "token_usage": {"available": False, "model_calls": 1}}],
        model_name="gemini-test",
        input_price_per_million=1.0,
        output_price_per_million=2.0,
    )
    assert no_usage["status"] == "unavailable"
    assert no_usage["input_tokens"] is None


def test_report_generation_redacts_secrets(tmp_path: Path) -> None:
    assert "[REDACTED]" in redact_secrets("key=lsv2_pt_1234567890abcdef")
    report = {
        "evaluation_name": "Twiggy Genie M6",
        "timestamp_utc": "2026-12-25T12:00:00+00:00",
        "dataset_path": "backend/data/intents.json",
        "dataset_sha256": "abc123def456",
        "git_commit": "575defd",
        "python_version": "3.11.9",
        "model_name": "gemini-test",
        "tool_mode": "native",
        "seed": 42,
        "environment": "test",
        "available_intents": 40,
        "selected_intents": 1,
        "selected_intent_ids": [1],
        "attempted": 1,
        "passed": 1,
        "failed": 0,
        "errors": 0,
        "not_run": 0,
        "task_success_rate": 100.0,
        "constraint_violations": {"critical": 0, "high": 0, "medium": 0, "low": 0, "total": 0},
        "tool_call_stats": {"executed_intents": 1, "total_tool_calls": 1, "average_tool_calls": 1.0, "successful_calls": 1, "failed_calls": 0, "blocked_calls": 0, "by_tool": {"search_restaurants": 1}},
        "latency_stats": {"average_latency_ms": 500.0, "min_latency_ms": 500.0, "max_latency_ms": 500.0, "median_latency_ms": 500.0, "p95_latency_ms": None},
        "cost_stats": {"model_name": "gemini-test", "model_calls": 1, "intents_with_token_usage": 0, "total_executed_intents": 1, "incomplete_coverage": True, "input_tokens": None, "output_tokens": None, "total_tokens": None, "estimated_total_cost_usd": None, "status": "unavailable", "reason": "No usage"},
        "results": [{"intent_id": 1, "status": "PASS", "reason": "Secret sb_secret_TOPSECRET hidden", "latency_ms": 500.0, "tool_metrics": {"total_calls": 1}, "violations": []}],
    }
    json_path, md_path = write_reports(report, tmp_path)
    assert "sb_secret_" not in json_path.read_text(encoding="utf-8")
    assert "sb_secret_" not in md_path.read_text(encoding="utf-8")
    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed["task_success_rate"] == 100.0
