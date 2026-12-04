# CARE Engineering Audit Report

- **Repository:** `https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022`
- **Audit Baseline:** Branch `fix/order-status-intent-and-api-fallback` created from `care-upstream/main` (`af49ffddcc5e82a30786654f28fb436b35898863`)
- **Scope:** Full-stack backend (`server.py`, `decision_engine.py`, `agent/`, `utils/`, `tools/`), Anna Executa adapter (`anna-integration/`), Next.js frontend (`frontend/`), and deployment configs (`render.yaml`, Vercel endpoint wiring).

---

## 1. Live Production Baseline Probes

Prior to making local edits, the live deployed endpoints were inspected (read-only):

- **Render Backend API:** `https://care-api-aytm.onrender.com`
  - `GET /` returned HTTP `200` (`status: "running"`).
  - `GET /health` returned HTTP `200` (`{"status": "healthy"}`).
  - `OPTIONS /process` with `Origin: https://care-frontend-five.vercel.app` returned HTTP `200`.
  - Baseline defects confirmed on live `/process` (`af49ffd`):
    1. `"Where is my order ORD-1008?"` (`henry.marsh@email.com`) returned `shipping_status_check` with `"Order tracking information provided."` even though `ORD-1008` is `delivered` (`2024-03-08`).
    2. `"What is the current status of ORD-1008?"` (`henry.marsh@email.com`) fell through to `knowledge_base_inquiry`.
    3. `"Check ORD-9999."` (`henry.marsh@email.com`) returned generic `ask_clarification` without telling the caller `ORD-9999` was not found.
- **Vercel Frontend:** `https://care-frontend-five.vercel.app/`
  - Returned HTTP `200`; client bundle embedded `https://care-api-aytm.onrender.com`.
- **Tooling / API Limits Observed:**
  - Unauthenticated GitHub `/deployments` REST query returned HTTP `403` rate-limit exceeded.
  - `gh` and `render` CLIs were not installed locally; `vercel` CLI was unauthenticated.

---

## 2. Root-Cause Findings Across Stack

### Issue A — Intent Classification & Parsing (`utils/input_parser.py`)
- No dedicated `order_status` intent category existed; phrases such as `"Can you check my order status?"`, `"Has my order been delivered?"`, `"Is my order still processing?"`, `"Can I track my order?"`, `"I want an update on my order."`, `"Has ORD-1008 shipped?"`, and `"Check ORD-9999."` fell back to `inquiry` (`confidence: 0.5`).
- Contractions (`don't`, `won't`, `can't`), whitespace irregular formatting, negation (`not damaged`), and conflicting intent patterns (`Should I cancel or keep it?`) were handled inconsistently.
- Parser confidence inflated purely with character length (`len(text) > 50`), risking overly high confidence on repetitive filler text.

### Issue B — Confidence Threshold Overwrite (`utils/dynamic_helpers.py`)
- `create_dynamic_ticket()` overrode explicit intents below parser `confidence < 0.6` to `ask_clarification` even when a valid order and domain intent were present.

### Issue C — Order Resolution & Ownership Boundaries (`utils/dynamic_helpers.py`, `server.py`, `anna-integration/executas/care_support/adapter.py`)
- When a multi-order customer (`C008` Henry Marsh owning `ORD-1008` and `ORD-1014`) omitted an order ID and product hint, `find_relevant_order()` risked guessing an order instead of refusing ambiguity and asking the customer to identify which order they meant.
- `/process` in `server.py` did not expose an optional `order_id` field, did not differentiate cross-customer unauthorized access (`ORD-1001` queried by `henry.marsh@email.com`) from nonexistent orders (`ORD-9999`) with an explicit `403`, and did not return structured `identity_mismatch` (`400`) vs `order_conflict` (`400`) errors.

### Issue D — Decision Engine Status Truthfulness (`decision_engine.py`, `agent/brain.py`, `utils/result_formatter.py`, `utils/decision_explainer.py`)
- `DecisionEngine.process_ticket()` lacked an explicit `order_status` branch and returned `"Order tracking information provided."` for `shipping_inquiry` even when the stored order was `delivered` or `processing`.
- `Order` dataclass lacked `order_date` and `delivery_date`, and `Ticket` lacked resolution metadata (`missing_info`, `candidate_order_ids`, `explicit_order_requested`).
- `ResultFormatter.format_result()` could downgrade inferred read-only single-order status lookups under `0.7` confidence, and lacked an explicit `result_state` field (`completed`, `simulated`, `recommended`, `needs_info`, `failed`, `error`).
- `utils/confidence_calculator.py` had a Python ternary precedence bug (`score + 0.25 if not product_hint else 0.0`) that could zero out `data_completeness` when both `order_id_hint` and `product_hint` were present.

### Issue E & F — Frontend Silent Mock Fallback, Lint Failures, and Fake Latency (`frontend/`)
- `frontend/app/page.tsx` caught backend/network/HTTP failures and silently substituted `getMockResponse(text)`, displaying fake `"Refund Approved"` decisions to users with no indication of backend failure.
- `frontend/lib/api.ts` had no request timeout (`AbortController`), no response schema validation, no typed error distinction (`timeout`, `network`, `http`, `invalid_response`, `config`), and no optional `order_id` payload field.
- Baseline `npm run lint` failed (exit code `1`) with two `react-hooks/set-state-in-effect` errors (`DecisionView.tsx:94` and `LoadingFlow.tsx:38`).
- `DecisionView.tsx` displayed random fabricated latencies via `useSimulatedLatency()` instead of server `processing_time_ms` and rendered `cancel`/`refund` labels without clarifying local simulation boundaries.

### Issue G & H — FastAPI Hardening & Render CORS (`server.py`, `render.yaml`)
- `_DEFAULT_CORS_ORIGINS` and `render.yaml` omitted the live frontend origin `https://care-frontend-five.vercel.app`.
- Uncaught exceptions in `server.py` returned HTTP `200` with `ProcessResponse(decision_type="escalate", ...)` instead of HTTP `500` with sanitized error metadata.
