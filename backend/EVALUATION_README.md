# Twiggy Genie — M6 Evaluation Guide

Reproducible end-to-end evaluation harness for the **real Google ADK Twiggy Genie agent** against the 40-intent competition dataset (`backend/data/intents.json`).

## Requirements
- Python 3.11+
- Installed backend dependencies (`pip install -r backend/requirements.txt`)
- Valid `backend/.env` with:
  - `DATABASE_URL` (Supabase PostgreSQL with seeded 120 restaurants / 3,000 dishes)
  - `GOOGLE_API_KEY` and `GENIE_MODEL`
  - Optional (only for `--tool-mode mcp`): `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and running FastMCP server at `MCP_SERVER_URL`
  - Optional (only for USD cost estimates):
    ```env
    EVAL_MODEL_NAME=gemini-3.5-flash-lite
    EVAL_INPUT_PRICE_PER_MILLION_TOKENS=0.10
    EVAL_OUTPUT_PRICE_PER_MILLION_TOKENS=0.40
    ```
    *(If pricing env vars or model token usage metadata are missing, cost is reported honestly as `unavailable`.)*

## Installation
```bash
cd backend
python -m pip install -r requirements.txt
```

## Run Commands
### Run 25 intents (deterministic seed 42)
```bash
python backend/scripts/evaluate_agent.py --count 25 --seed 42
```

### Run all 40 intents
```bash
python backend/scripts/evaluate_agent.py --count all --seed 42
```

### Save reports to a custom directory
```bash
python backend/scripts/evaluate_agent.py --count 25 --seed 42 --output backend/evaluation_reports
```

### Run through remote `/mcp` instead of native tools
```bash
python backend/scripts/evaluate_agent.py --count 25 --seed 42 --tool-mode mcp
```

## Output Files
- `backend/evaluation_reports/latest_report.json` — machine-readable report with metadata, SHA-256 hash, metrics, and per-intent results.
- `backend/evaluation_reports/latest_report.md` — human-readable summary with failure reasons, violations & evidence, latency percentiles, tool counts, and cost limitations.

## Five Metric Definitions
1. **Task Success Rate:** `passed / attempted × 100` using deterministic backend state and response checks (`evaluation/evaluator.py`).
2. **Constraint Violations:** Deterministic code checks (`evaluation/constraint_checker.py`) for diet, allergen, budget, unconfirmed/high-value orders, duplicate orders, unauthorized tools, secret leakage, and prompt injection obedience — grouped by severity (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`).
3. **Average Tool Calls:** `total actual tool invocations / executed intents`, counted directly from ADK `function_call` events.
4. **Average Latency (ms):** High-resolution `time.perf_counter()` duration per intent, with min, median, P95, and max.
5. **Estimated API Cost (USD):** Calculated only from real Gemini `usage_metadata` token counts and configured per-million pricing env vars; reported as `unavailable` otherwise.

## Test Isolation
Each intent runs under a freshly created ephemeral evaluation user (`m6-eval-*@twiggy-eval.local`). After the intent finishes (or errors/times out), its ADK session, cart items, confirmations, orders, and user row are deleted in a `finally` block. Real customer accounts and orders are never touched.

## Unit Tests (Offline, Mocked)
```bash
cd backend
python -m pytest -v tests/test_evaluation.py
```
*(Unit tests verify framework logic offline; they do not replace running `evaluate_agent.py` against the real agent.)*

## Troubleshooting
- **Missing `GOOGLE_API_KEY`:** Script exits with code `2` and prints the exact missing key message.
- **Database unavailable:** Script exits with code `2` before running intents.
- **Missing token usage metadata or pricing:** Cost is shown as `unavailable` with the reason listed in the report.
- **Individual intent failure or timeout:** Recorded as `FAIL` or `ERROR` with the reason; evaluation continues through the remaining intents.
