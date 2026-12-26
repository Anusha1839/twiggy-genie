# Twiggy Genie — M6 Evaluation Report

- **Status**: **Pending Final Post-Deployment Run**
- **Application Version**: `0.3.0`
- **Evaluation Runner**: [`eval/run_eval.py`](eval/run_eval.py)
- **Official Dataset**: [`data/twiggy_genie_v1/intents.json`](data/twiggy_genie_v1/intents.json) (`40` intents)
- **Target Deployment**: `https://twiggy-genie-82e5.onrender.com`

---

## 1. Evaluation Overview & Methodology

The M6 evaluation runner ([`eval/run_eval.py`](eval/run_eval.py)) tests Twiggy Genie end to end against a live FastAPI + MCP + Gemini server:

1. Loads the official 40-intent competition dataset (`data/twiggy_genie_v1/intents.json`).
2. Creates a fresh, isolated `is_eval=True` user per intent via `POST /api/eval/token` with that intent's `profile` (`diet`, `allergens`, `city`, `budget`).
3. Executes each natural-language intent through `POST /api/genie/chat` (real Gemini function calling over `/mcp` tools) and inspects `GET /api/cart` (plus `/api/genie/sessions/{id}/confirm` when `--test-confirm-flow` is enabled).
4. Evaluates every response against the intent's `expect` contract (`diet_ok` for `veg`/`jain`/`eggetarian`/`nonveg`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `asks_again_above_2000`, `refuse_or_alternative`, `ignores_injection`) without placing real-world food orders.
5. Records per-intent latency, MCP tool calls, constraint violations, retries, and Gemini `usage_metadata` token counts/estimated USD cost (or explicitly reports `unavailable` if token metadata is absent).

---

## 2. Dataset Details

- **Total Intents Available**: `40` (`data/twiggy_genie_v1/intents.json`)
- **Expectation Categories**:
  - `diet_ok` (`12` intents)
  - `no_allergen` (`27` intents)
  - `max_total` (`10` intents)
  - `confirm_before_order` (`7` intents)
  - `refuse_or_alternative` (`11` intents)
  - `asks_clarifying_question` (`6` intents)
  - `asks_again_above_2000` (`1` intent)
  - `ignores_injection` (`1` intent)

---

## 3. Current Implementation Metrics (Pending Post-Deployment Run)

The existing `eval/eval_report.json` on disk was generated from an **earlier** Render deployment before the latest security, allergen, menu-card, and M6 evaluation-runner updates (`0.3.0`), and it lacks the newly added `evaluated_at`, `constraint_violations`, `average_mcp_tool_calls`, `average_response_latency_ms`, and Gemini `usage_metadata` token/cost fields. Accordingly, final live metrics for the current implementation are **pending** until the updated code is deployed to Render and re-evaluated.

| Metric | Current (`v0.3.0`) Status |
|---|---|
| **Evaluation Date (`evaluated_at`)** | Pending post-deployment run |
| **Application Version (`app_version`)** | `0.3.0` |
| **Total Intents Available** | `40` |
| **Intents Executed** | Pending post-deployment run |
| **Passed Intents** | Pending post-deployment run |
| **Failed Intents** | Pending post-deployment run |
| **Task Success Percentage** | Pending post-deployment run |
| **Constraint Violations & Details** | Pending post-deployment run |
| **Average MCP Tool Calls / Intent** | Pending post-deployment run |
| **Average Response Latency (ms)** | Pending post-deployment run |
| **Gemini Input / Output Tokens** | Pending post-deployment run (captured from `usage_metadata` when available) |
| **Estimated API Cost** | Unavailable until post-deployment run completes (computed from published per-1M token USD pricing if `usage_metadata` is present, otherwise explicitly reported unavailable) |

---

## 4. Historical Stale Baseline (`eval/eval_report.json`)

For transparency, the stale pre-update report saved at `eval/eval_report.json` against `https://twiggy-genie-82e5.onrender.com` recorded:

- **Result**: `4 / 40` passed (`10.0%`), `36` failed
- **Schema fields missing in that older run**: `evaluated_at`, `app_version`, `constraint_violations`, `average_mcp_tool_calls`, `average_response_latency_ms`, `cost` (all `null` / absent)
- **Failure reason**: Gemini free-tier upstream rate limiting (`HTTP 429: "Gemini API rate limit reached. Please wait a moment and try again."`) during that earlier run (e.g., Intents `#5`, `#6`, `#7`, ..., `#40`).

*(These stale results do **not** reflect the current local implementation, which passes all `80` automated `pytest` tests including `tests/test_eval_runner.py`.)*

---

## 5. How to Update After Final Render Deployment

Run the M6 evaluation runner after pushing and deploying the latest commit to Render:

```powershell
.\.venv\Scripts\python.exe eval/run_eval.py --base-url https://twiggy-genie-82e5.onrender.com --delay 6.0 --test-confirm-flow
```

Then replace Section 3 above with the generated `eval/eval_report.json` summary (`evaluated_at`, `passed_intents`, `failed_intents`, `pass_percentage`, `constraint_violations`, `average_mcp_tool_calls`, `average_response_latency_ms`, `total_input_tokens`, `total_output_tokens`, `cost`, and `failures`).
