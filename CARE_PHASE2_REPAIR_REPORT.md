# CARE Phase 2 Repair Report

- **Branch:** `fix/care-vague-intent-production-hardening` (based on `care-upstream/main` @ `dda9ec4`)
- **Scope:** Vague intent handling, confidence calibration, frontend runtime/cold-start hardening, and regression/security test expansion without architectural rewrites or regressions.

---

## Exact Files Changed

### Backend & Shared Engine
1. [utils/input_parser.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/input_parser.py)
   - Expanded `_POLICY_INQUIRY_RE` for genuine general policy/warranty/exchange/return-window FAQs so they continue routing to `inquiry` (`knowledge_base_inquiry`).
   - Added `is_policy_question` flag to `parse_user_input()` output.
   - Restricted fallback conversational product-dissatisfaction ambiguity via `_AMBIGUOUS_DISSATISFACTION_RE` (`"not what i wanted"`) while routing all unclassified/vague inputs (`"I need some help with something."`, `"Help me."`, `"I have a problem."`, `"Can someone assist me?"`, `"Something is wrong with my order."`) to `issue_type="ask_clarification"`, `intent="clarification"`, `is_ambiguous=True`.
   - Updated `_CATEGORY_PATTERNS["order_status"]` to also accept `checking`/`tracking` phrasing (`"help checking my order status"`).
   - Capped `_calculate_confidence()` for conflicting (`<= 0.40`) and ambiguous/`ask_clarification` inputs (`<= 0.45`).

2. [utils/confidence_calculator.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/confidence_calculator.py)
   - Kept empty inputs calibrated cleanly to `0.0`.
   - Added `is_policy_question` recognition in `_calculate_policy_clarity()` while preserving the `[0.0, 0.20]` scale.
   - Added `-0.10` penalty for missing order context on non-policy-FAQ inputs and for `ask`/`ask_clarification`/ambiguous requests in `_calculate_risk_penalty()`.
   - Capped `calculate_breakdown()` at `<= 0.45` when `is_ambiguous`, `is_conflicting`, or `issue_type in ("ask_clarification", "ask")`.
   - Fixed `_generate_confidence_reason()` so `"complete data"` is only reported when `data_completeness >= 0.75`.

3. [decision_engine.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/decision_engine.py)
   - Added `_clarification_output()` to generate meaningful, contextual clarifying questions (differentiating generic vs order-mentioning vs multi-order prompts without inventing categories like `damaged` or triggering `knowledge_base_inquiry`), calibrated to `0.35` (no order) or `0.40` (order attached).
   - Updated `_missing_order_output()` (`ask`, `order_validation`) confidence from `0.85` to `0.40` so missing/unknown/ambiguous orders never report High Confidence.
   - Updated generic unreasoned `refund` `ask_clarification` confidence from `0.65` to `0.45`.

4. [utils/result_formatter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/result_formatter.py)
   - Calibrated post-formatting confidence caps (`<= 0.45`) on downgraded outcomes, `order_validation`/`identity_validation` `ask` outcomes, and ambiguous non-fraud `ask_clarification` decisions before `_ClarDecision` and `_generate_confidence_reason()` run.
   - Left valid read-only `order_status_check` / `shipping_status_check` / `refund_status` confidences untouched (`0.85`–`0.95`).

5. [server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py) & [anna-integration/executas/care_support/adapter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/adapter.py)
   - Calibrated missing/unknown/conflicting customer identity responses to `confidence=0.35` with explicit `confidence_reason`.
   - Updated `server.py` explicit `unknown_order` fallback guard to also cap `confidence=0.40`.

### Frontend Reliability
6. [frontend/app/layout.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/layout.tsx)
   - Removed raw `<head>` and external `fonts.googleapis.com` stylesheet links, eliminating duplicate `<link>` injection, external font network dependency, and ESLint's `@next/next/no-page-custom-font` warning.

7. [frontend/app/error.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/error.tsx) & [frontend/app/global-error.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/global-error.tsx)
   - Added App Router route-level and root-level error boundaries with `ChunkLoadError` detection and safe one-click reload/retry recovery.

8. [frontend/lib/api.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/lib/api.ts) & [frontend/app/page.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/page.tsx)
   - Increased default request timeout to `45000ms` to survive Render free-tier cold starts; added non-blocking `warmUpBackend()` `/health` pre-warm on page mount plus unmount `AbortController` cleanup.
   - Refactored `isDemoMockEnabled()` to statically read `process.env.NODE_ENV` and `process.env.NEXT_PUBLIC_CARE_DEMO_MODE` without bundler-unsafe default-parameter `process.env` references.
   - Validated API URL protocol (`http`/`https`), prevented HTTPS production origins from falling back to `http://localhost:8000`, and added friendly gateway (`502`/`503`/`504`) error messages.

### Automated Tests & Reports
9. [tests/test_care_phase2_hardening.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/tests/test_care_phase2_hardening.py)
10. [frontend/tests/api.test.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/tests/api.test.ts)
11. `CARE_PHASE2_ENGINEERING_AUDIT.md`, `CARE_PHASE2_REPAIR_REPORT.md`, `CARE_PHASE2_TEST_REPORT.md`
