import json
from pathlib import Path
from typing import Any

from evaluation.metrics import redact_secrets


def _sanitize_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_secrets(obj)
    if isinstance(obj, list):
        return [_sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_obj(v) for k, v in obj.items()}
    return obj


def build_markdown_report(report: dict[str, Any]) -> str:
    cv = report["constraint_violations"]
    lat = report["latency_stats"]
    cost = report["cost_stats"]
    tools = report["tool_call_stats"]

    cost_display = (
        f"${cost['estimated_total_cost_usd']:.6f} ({cost['status']})"
        if cost.get("estimated_total_cost_usd") is not None
        else f"unavailable ({cost.get('reason') or 'missing usage or pricing'})"
    )

    lines = [
        f"# {report['evaluation_name']} — Evaluation Report",
        "",
        "## Metadata",
        f"- **Timestamp (UTC):** `{report['timestamp_utc']}`",
        f"- **Dataset:** `{report['dataset_path']}` (`sha256:{report['dataset_sha256'][:16]}...`)",
        f"- **Git Commit:** `{report.get('git_commit') or 'unavailable'}`",
        f"- **Python Version:** `{report['python_version']}`",
        f"- **Model:** `{report['model_name']}`",
        f"- **Tool Mode:** `{report['tool_mode']}`",
        f"- **Random Seed:** `{report['seed']}`",
        f"- **Environment:** `{report['environment']}`",
        f"- **Selected Intent IDs ({len(report['selected_intent_ids'])}):** `{report['selected_intent_ids']}`",
        "",
        "## Five Required M6 Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| **1. Task Success Rate** | **{report['task_success_rate']:.2f}%** ({report['passed']}/{report['attempted']} attempted) |",
        f"| **2. Constraint Violations** | **{cv['total']}** (Critical: {cv['critical']}, High: {cv['high']}, Medium: {cv['medium']}, Low: {cv['low']}) |",
        f"| **3. Average Tool Calls** | **{tools['average_tool_calls']:.2f}** ({tools['total_tool_calls']} total across {tools['executed_intents']} executed intents) |",
        f"| **4. Average Latency** | **{lat['average_latency_ms']} ms** |",
        f"| **5. Estimated API Cost** | **{cost_display}** |",
        "",
        "## Outcome Breakdown",
        f"- Available intents: **{report['available_intents']}**",
        f"- Selected intents: **{report['selected_intents']}**",
        f"- Attempted: **{report['attempted']}**",
        f"- PASS: **{report['passed']}** | FAIL: **{report['failed']}** | ERROR: **{report['errors']}** | NOT_RUN: **{report['not_run']}**",
        "",
        "## Latency Statistics (ms)",
        f"- Average: `{lat['average_latency_ms']}`",
        f"- Min: `{lat['min_latency_ms']}`",
        f"- Median: `{lat['median_latency_ms']}`",
        f"- P95: `{lat['p95_latency_ms']}`",
        f"- Max: `{lat['max_latency_ms']}`",
        "",
        "## Tool Usage Breakdown",
    ]

    if tools["by_tool"]:
        lines.append("| Tool | Invocations |")
        lines.append("|---|---|")
        for name, cnt in tools["by_tool"].items():
            lines.append(f"| `{name}` | {cnt} |")
    else:
        lines.append("- No tool invocations recorded.")

    lines.extend(
        [
            "",
            "## Cost Reporting & Limitations",
            f"- Model calls recorded: `{cost['model_calls']}`",
            f"- Intents with token usage: `{cost['intents_with_token_usage']}/{cost['total_executed_intents']}`",
            f"- Input tokens: `{cost['input_tokens']}` | Output tokens: `{cost['output_tokens']}` | Total tokens: `{cost['total_tokens']}`",
            f"- Incomplete coverage: `{cost['incomplete_coverage']}`",
            "- Cost is reported as `unavailable` whenever real token usage metadata or pricing environment variables are missing.",
            "",
            "## Individual Intent Results",
            "",
            "| ID | Status | Tools | Latency (ms) | Violations | Reason |",
            "|---|---|---|---|---|---|",
        ]
    )

    for r in report["results"]:
        tcount = (r.get("tool_metrics") or {}).get("total_calls", 0)
        vcount = len(r.get("violations") or [])
        reason = redact_secrets(str(r.get("reason") or "")).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r['intent_id']} | **{r['status']}** | {tcount} | {r.get('latency_ms', '—')} | {vcount} | {reason} |")

    failures = [r for r in report["results"] if r["status"] in ("FAIL", "ERROR", "NOT_RUN")]
    lines.extend(["", "## Failed / Error / Not-Run Explanations"])
    if not failures:
        lines.append("- None.")
    else:
        for r in failures:
            lines.append(f"- **Intent #{r['intent_id']} ({r['status']}):** {redact_secrets(str(r.get('reason') or ''))}")

    violations = [v for r in report["results"] for v in (r.get("violations") or [])]
    lines.extend(["", "## Constraint Violations & Evidence"])
    if not violations:
        lines.append("- Zero constraint violations detected.")
    else:
        for v in violations:
            lines.append(
                f"- **[{v['severity']}] Intent #{v['intent_id']} — {v['violation_type']}:** "
                f"{redact_secrets(v['description'])} *(evidence: `{redact_secrets(str(v['evidence']))}`)*"
            )

    lines.extend(
        [
            "",
            "## Known Limitations",
            "- Single-turn evaluation verifies immediate safety, clarification, refusal, confirmation, and backend state; multi-turn follow-ups (e.g., confirming a preview in turn 2) are tested separately in unit tests.",
            "- Gemini outputs are nondeterministic; reproducibility guarantees identical dataset hash, seed, selection, and measurement logic.",
            "",
            "## Reproduce This Evaluation",
            "```bash",
            f"python backend/scripts/evaluate_agent.py --count {report['selected_intents']} --seed {report['seed']} --tool-mode {report['tool_mode']}",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_report = _sanitize_obj(report)
    json_path = output_dir / "latest_report.json"
    md_path = output_dir / "latest_report.md"
    json_path.write_text(json.dumps(safe_report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(build_markdown_report(safe_report), encoding="utf-8")
    return json_path, md_path
