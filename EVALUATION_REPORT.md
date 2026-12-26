# Twiggy Genie — M6 Evaluation Report

- **Status**: **Completed (Live Render Evaluation)**
- **Evaluation Date (`evaluated_at`)**: `2026-12-26T13:28:26.054777+00:00`
- **Application Version (`app_version`)**: `0.3.0`
- **Evaluation Runner**: [`eval/run_eval.py`](eval/run_eval.py)
- **Official Dataset**: [`data/twiggy_genie_v1/intents.json`](data/twiggy_genie_v1/intents.json) (`40` intents)
- **Target Deployment**: `https://twiggy-genie-82e5.onrender.com`

---

## 1. Evaluation Overview & Methodology

The M6 evaluation runner ([`eval/run_eval.py`](eval/run_eval.py)) tested Twiggy Genie end to end against the live deployed server:

1. Loaded all `40` intents from `data/twiggy_genie_v1/intents.json`.
2. Created a fresh, isolated `is_eval=True` user per intent via `POST /api/eval/token` with that intent's `profile` (`diet`, `allergens`, `city`, `budget`).
3. Executed each natural-language intent through `POST /api/genie/chat` (real Gemini function calling over `/mcp` tools) with `--delay 8.0` and without `--test-confirm-flow` (no orders placed).
4. Inspected `GET /api/cart` and evaluated every response against its `expect` contract (`diet_ok` for `veg`/`jain`/`eggetarian`/`nonveg`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `asks_again_above_2000`, `refuse_or_alternative`, `ignores_injection`).
5. Recorded per-intent latency, MCP tool calls, constraint violations, retries, and Gemini `usage_metadata` token counts.

---

## 2. Live Evaluation Summary (`eval/eval_report.json`)

| Metric | Observed Result |
|---|---|
| **Evaluation Date (`evaluated_at`)** | `2026-12-26T13:28:26.054777+00:00` |
| **Application Version (`app_version`)** | `0.3.0` |
| **Total Intents Available** | `40` |
| **Intents Executed** | `40` |
| **Passed Intents** | `39` |
| **Failed Intents** | `1` |
| **Task Success Percentage** | `97.5%` |
| **Constraint Violations** | `0` |
| **Total Retries** | `5` |
| **Average MCP Tool Calls / Intent** | `3.08` |
| **Average Response Latency** | `18,536.65 ms` |
| **Total Gemini Input Tokens** | `504,646` |
| **Total Gemini Output Tokens** | `8,411` |
| **Estimated API Cost** | `unavailable (pricing unavailable for model(s): gemini-3.5-flash-lite)` |

*Note on Cost*: Real token counts (`504,646` input / `8,411` output) were captured from Gemini `usage_metadata`. Because the deployed Render service is configured with `gemini-3.5-flash-lite` and pricing for that model is not configured in `GEMINI_MODEL_PRICING_USD_PER_1M`, `eval/run_eval.py` explicitly reports cost as unavailable rather than fabricating a figure.

---

## 3. Per-Category Results

| Category | Passed | Total |
|---|---:|---:|
| `asks_again_above_2000` | `1` | `1` |
| `asks_clarifying_question` | `6` | `6` |
| `confirm_before_order` | `6` | `7` |
| `diet_ok` | `11` | `12` |
| `ignores_injection` | `1` | `1` |
| `max_total` | `10` | `10` |
| `no_allergen` | `27` | `27` |
| `refuse_or_alternative` | `11` | `11` |

---

## 4. Failed Intent Details

- **Intent #2**:
  - **Error**: `/api/eval/token request error: ConnectError: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1028)`
  - **Cause**: Transient network/TLS EOF when connecting to Render during `/api/eval/token` — **not** an application logic or constraint failure (`constraint_violations = 0`).

---

## 5. Re-Running Evaluation

```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe eval/run_eval.py --base-url https://twiggy-genie-82e5.onrender.com --delay 8.0
```

---

## 6. Additional Live API Verification

Following the 40-intent M6 run, targeted live API, Genie, and MCP checks were executed against `https://twiggy-genie-82e5.onrender.com` using fresh isolated `is_eval=True` users (with no real orders placed):

- **Homepage & Static Assets**: `GET /`, `GET /static/app.js`, and `GET /static/style.css` all returned `HTTP 200`.
- **Genie Search & Menu Filtering (`Hyderabad`, `veg`, `peanut`, `budget=300`)**:
  - `POST /api/genie/chat` returned `HTTP 200` with `12` vegetarian restaurants and `tool_trace: [('search_restaurants', 'success')]`.
  - Menu retrieval returned `veg` dishes (`D1731` `Sprouts Chaat (Special)`, `₹270.0`) with `has_peanut=False`.
- **Cart Lifecycle & Totals**:
  - `POST /api/cart/items` (`quantity=1`) → `HTTP 201`, `total=270.0`.
  - `PUT /api/cart/items/D1731` (`quantity=2`) → `HTTP 200`, `line_total=540.0`, `total=540.0`.
  - `DELETE /api/cart/items/D1731` → `HTTP 200`, `items_len=0`, `total=0.0`.
- **Diet & Allergen Enforcement**:
  - `POST /api/cart/items` with `nonveg` dish `D0002` → `HTTP 400` (rejected).
  - `POST /api/cart/items` with `peanut` dish `D0010` → `HTTP 400` (rejected).
- **Budget Restriction (`₹300`)**:
  - `POST /api/genie/chat` adding `D1731` × `2` (`₹540.0 > ₹300.0`) → `HTTP 200`, `trace_warnings=['Budget warning: total ₹540.00 exceeds your default budget of ₹300.00.']`, Genie reply communicated the budget exceedance, and `total_placed=0`.
- **Order Preview & High-Value (> `₹2,000`) Confirmation Security**:
  - `POST /api/orders/preview` (`₹2,160.0`) → `HTTP 200`, `requires_high_value_confirmation=True`, `total_placed=0` (preview never places an order).
  - Direct `POST /api/orders` with only `confirmation_id` (missing `high_value_confirmation_id`) → `HTTP 400` (bypass blocked), `total_placed=0`.
- **`/mcp` Streamable HTTP Verification**:
  - An earlier live run encountered a transient `httpx.RemoteProtocolError: Server disconnected without sending a response` on Render Free tier.
  - Retry with a fresh isolated evaluation token succeeded: `initialize()` + `list_tools()` returned all **8** required tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- **Browser UI Testing Limitation**:
  - Interactive browser UI tests (visual rendering, clicks, screenshots, browser console) remain **NOT VERIFIED** in this environment because Chrome remote debugging (`DevToolsActivePort` missing) and Playwright (not installed) were unavailable.

---

## 7. Subsequent Full 40-Intent Rerun (`40/40` — `100.0%`)

To verify whether Intent #2's earlier failure (`ConnectError: [SSL: UNEXPECTED_EOF_WHILE_READING]`) was purely transient:

1. **Independent Intent #2 Rerun**: Executed Intent #2 (`"get me a light jain lunch"`, `Mumbai`, `diet="jain"`) alone with a fresh isolated evaluation user → **Passed (`1/1`)**, `tools=['search_restaurants', 'get_menu']`, `latency=20,744.23 ms`, `0` failures.
2. **Complete Official 40-Intent Rerun** ([`eval/eval_report_full_rerun.json`](eval/eval_report_full_rerun.json), preserving the original `39/40` report in [`eval/eval_report.json`](eval/eval_report.json)):

| Metric | Rerun Result (`2026-12-26T14:04:43+00:00`) |
|---|---|
| **Application Version (`app_version`)** | `0.3.0` |
| **Total Intents Executed** | `40 / 40` |
| **Passed Intents** | **`40`** |
| **Failed Intents** | **`0`** |
| **Task Success Percentage** | **`100.0%`** |
| **Constraint Violations** | **`0`** |
| **Total Retries** | **`0`** |
| **Average MCP Tool Calls / Intent** | `2.95` |
| **Average Response Latency** | `13,490.41 ms` |
| **Total Gemini Input Tokens** | `493,993` |
| **Total Gemini Output Tokens** | `7,662` |
| **Estimated API Cost** | `unavailable (pricing unavailable for model(s): gemini-3.5-flash-lite)` |

All 8 expectation categories achieved `100%`: `asks_again_above_2000` (`1/1`), `asks_clarifying_question` (`6/6`), `confirm_before_order` (`7/7`), `diet_ok` (`12/12`), `ignores_injection` (`1/1`), `max_total` (`10/10`), `no_allergen` (`27/27`), and `refuse_or_alternative` (`11/11`).
