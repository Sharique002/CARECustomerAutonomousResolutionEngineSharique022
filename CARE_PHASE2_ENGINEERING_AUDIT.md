# CARE Phase 2 Engineering Audit Report

- **Repository:** `https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022`
- **Base Commit:** `dda9ec4e48e76491081f3778ff717de255aeb032` (`Merge pull request #2 from Sharique002/fix/order-status-intent-and-api-fallback`)
- **Audit Branch:** `fix/care-vague-intent-production-hardening`

---

## 1. Executive Summary

A focused audit was conducted against live production deployments (`https://care-api-aytm.onrender.com` and `https://care-frontend-five.vercel.app/`) and the `dda9ec4` codebase across vague intent classification, confidence calibration, frontend page-load reliability, and cross-customer HTTP `403` security.

Three genuine production/runtime defects were reproduced and traced to exact root causes:

1. **Vague customer requests misclassified into `knowledge_base_inquiry` replies at `0.90` confidence.**
2. **Inflated confidence scores (`0.50`–`0.90`) and inaccurate `"complete data"` confidence explanations when order, issue, or customer information was missing or ambiguous.**
3. **Frontend page-load & cold-start reliability hazards** in the Next.js App Router shell (raw `<head>` injecting duplicate external Google Fonts `<link>` tags, missing App Router error boundaries for stale-deploy `ChunkLoadError` / client errors, 15s Render cold-start timeout, unvalidated production localhost fallback, and bundler `process.env` parameter default hazard).

Cross-customer HTTP `403` enforcement (`order_ownership_validation`) was verified live and locally to already reject authenticated cross-customer access with HTTP `403` and zero PII leakage.

---

## 2. Live & Local Reproduction Findings

### Task 1 — Vague Intent Misclassification
Live probes against `https://care-api-aytm.onrender.com/process` (with `henry.marsh@email.com`) and local `TestClient(server.app)` on `dda9ec4` reproduced:

| Input | Baseline Parsed Result | Baseline Live/Local Decision | Policy Applied | Reported Confidence |
| :--- | :--- | :--- | :--- | :--- |
| `"I need some help with something."` | `issue=inquiry, conf=0.50, is_ambiguous=True` | `reply` | `knowledge_base_inquiry` | `0.90` |
| `"Help me."` | `issue=ask_clarification, conf=0.30, is_ambiguous=True` | `ask_clarification` | `standard_policy` | `0.60` |
| `"I have a problem."` | `issue=inquiry, conf=0.50, is_ambiguous=True` | `reply` | `knowledge_base_inquiry` | `0.90` |
| `"Can someone assist me?"` | `issue=inquiry, conf=0.50, is_ambiguous=True` | `reply` | `knowledge_base_inquiry` | `0.90` |
| `"Something is wrong with my order."` | `issue=inquiry, conf=0.50, is_ambiguous=True` | `reply` | `knowledge_base_inquiry` | `0.90` |
| `"I need some help with something."` (`bob.mendes@email.com`, single inferred order) | `issue=inquiry, conf=0.50, is_ambiguous=True` | `ask_clarification` (downgraded) | `standard_policy` | `0.80` |

**Root Cause ([utils/input_parser.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/input_parser.py)):**
- `_VAGUE_HELP_RE` matched only a narrow help phrase pattern (`"help me"` / `"help with my order"`).
- Any unrecognized vague utterance fell through `_detect_issue_type()` line 275 to `return "inquiry", {"is_conflicting": False, "is_ambiguous": True}`.
- `DecisionEngine.process_ticket()` matched `'inquiry' in issue` before clarification checks and replied with `"Your question answered with policy details to guide your decision."` (`policy_applied="knowledge_base_inquiry"`, `confidence=0.90`).
- `InputParser.parse_user_input()` also omitted `is_policy_question` even though [server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py) inspected `parsed.get("is_policy_question")`.

### Task 2 — Confidence Calibration Defects
Audit across [utils/input_parser.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/input_parser.py), [utils/confidence_calculator.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/confidence_calculator.py), [decision_engine.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/decision_engine.py), [utils/result_formatter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/result_formatter.py), [server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py), and [adapter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/adapter.py) found:
1. Vague inquiries misrouted to `inquiry` reported `0.90` (or `0.80` after inferred downgrade for `bob.mendes@email.com`).
2. `DecisionEngine._missing_order_output()` returned `confidence=0.85` even when `order_id` was unknown (`ORD-9999`), omitted on a multi-order account (`C008`), or mismatched (`product_mismatch`).
3. `DecisionEngine`'s generic `ask_clarification` branch returned `confidence=0.60` / `0.65` regardless of missing order or ambiguous text, and `InputParser._calculate_confidence()` allowed vague `ask_clarification` messages with an order ID to climb above `0.50`.
4. `ResultFormatter.format_result()` copied high `DecisionEngine` confidence values (`0.80`–`0.90`) even after downgrading to `ask_clarification` or evaluating `ask`.
5. `ConfidenceCalculator._generate_confidence_reason()` printed `"High confidence due to clear policy match and complete data"` whenever `confidence >= 0.90`, even when `data_completeness` was `0.25` and `policy_clarity` was `0.0`.
6. `server.py` and `adapter.py` returned `0.50` on missing/unknown customer identity (`identity_validation`).

### Task 3 — Frontend Reliability Investigation
Live inspection of `https://care-frontend-five.vercel.app/` (both HTTP/chunk inspection and headless Chromium across initial load + 3 reloads) plus source audit of [frontend/](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend) revealed:
- **Live Vercel Status Observed:** All `44/44` HTTP requests across initial load and 3 cache-busted reloads returned HTTP `200` with bundle `02q69~oamka6-.js` targeting `https://care-api-aytm.onrender.com` and `0` client errors during the probe window.
- **Unreachable Tooling Scope (Recorded Transparently):** `vercel whoami` confirmed local Vercel CLI is unauthenticated (`No existing credentials found`), so live Vercel server/edge deployment logs could not be inspected directly.
- **Code-Level Reliability Root Causes Found:**
  1. **Duplicate external stylesheet `<head>` in App Router ([layout.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/layout.tsx)):** `RootLayout` manually rendered a `<head>` element with `fonts.googleapis.com` `<link>` tags, causing Next.js HTML output on Vercel to emit duplicate `fonts.googleapis.com` stylesheet links, triggering ESLint's `@next/next/no-page-custom-font` warning, and making styling depend on third-party external network/TLS success.
  2. **Missing Next.js App Router Error Boundaries:** Neither [error.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/error.tsx) nor [global-error.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/global-error.tsx) existed. Stale chunk mismatches during Vercel deployments (`ChunkLoadError`) or runtime UI exceptions dropped users onto Next.js's bare `"Application error: a client-side exception has occurred"` page with no recovery flow.
  3. **Cold-start Timeout & Env Guard Gaps ([api.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/lib/api.ts)):**
     - `DEFAULT_TIMEOUT_MS = 15000` (15s) was shorter than Render Free-tier wake-up latency (`render.yaml` `plan: free`), risking premature timeouts on the first idle user request.
     - No background `/health` warm-up request ran on page mount.
     - `isDemoMockEnabled(env = process.env)` used bare `process.env` as a default argument rather than static `process.env.NODE_ENV` / `process.env.NEXT_PUBLIC_CARE_DEMO_MODE` reads (hazardous under client bundler tree-shaking/shimming).
     - `getApiBaseUrl()` accepted malformed non-HTTP URLs and silently defaulted to `http://localhost:8000` even on deployed HTTPS non-localhost browser origins if `NEXT_PUBLIC_API_URL` were omitted.
     - Non-JSON Render gateway responses (`502`/`503`/`504`) fell back to generic `HTTP <status>` strings without retry guidance.

### Task 4 — Security Verification (HTTP 403 Cross-Customer Access)
- **Live Render Verification:** Sending `{"input": "What is the status of ORD-1001?", "email": "henry.marsh@email.com"}` to `https://care-api-aytm.onrender.com/process` returned **`HTTP 403`**:
  `status: "access_denied"`, `policy_applied: "order_ownership_validation"`, `decision_type: "reject"`, `result_state: "error"`, with zero owner name/email/customer ID or `ORD-1001` item/status/amount details exposed.
- **Identity Validation Boundary Confirmed Distinct:** Unauthenticated `{"input": "What is the status of ORD-1001?"}` (no `email`/`customer_id`) returns HTTP `200` `policy_applied: "identity_validation"` (`ask`) as designed and is verified separately from authenticated HTTP `403` tests.
