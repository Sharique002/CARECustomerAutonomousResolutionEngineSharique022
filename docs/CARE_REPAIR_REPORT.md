# CARE Repair Report

- **Branch:** `fix/order-status-intent-and-api-fallback` (base `care-upstream/main` @ `af49ffd`)
- **Repository:** `https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022`

---

## 1. Summary of Changes by Subsystem

| Area | Files Modified / Added | Key Fixes Applied |
| :--- | :--- | :--- |
| Input Parsing | [input_parser.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/input_parser.py) | Contraction normalization, word-boundary patterns, explicit `order_status` intent separated from `shipping_inquiry` and `refund_status`, negation guard, conflict/vague-help detection, evidence-based confidence scoring without message-length inflation |
| Confidence Scoring | [confidence_calculator.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/confidence_calculator.py) | Counts `order_id_hint` + `order` safely (fixed ternary precedence bug), accounts for `processing`/`shipped`/`in_transit` statuses, applies ambiguity/conflict risk penalties |
| Order Resolution | [dynamic_helpers.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/dynamic_helpers.py) | Added `resolve_order_for_customer()` distinguishing `matched`, `unauthorized_order`, `unknown_order`, `multiple_orders`, `product_mismatch`, `no_orders`; stopped discarding explicit validated intents in `create_dynamic_ticket()` |
| Decision Core | [decision_engine.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/decision_engine.py), [brain.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/agent/brain.py) | Added `Order.order_date`/`delivery_date` & `Ticket.metadata`; added truthful `order_status_check` & status-aware `shipping_status_check` (distinguishing `delivered`, `processing`, `shipped`); targeted `_missing_order_output()` prompts; simulation-honest cancellation wording |
| Result Formatting | [result_formatter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/result_formatter.py), [decision_explainer.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/decision_explainer.py) | Exempted read-only status lookups from inferred confidence downgrades while preserving ambiguous-inquiry downgrade; added `result_state` (`completed`, `simulated`, `recommended`, `pending`, `needs_info`, `failed`) & `simulated`; added `cancel`/`reject`/`order_status` explainer copy |
| FastAPI Server | [server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py), [render.yaml](file:///d:/files/OneDrive/Desktop/CARE-Agent/render.yaml) | Added optional validated `order_id` on `ProcessRequest`, conflict detection (`order_conflict`, `identity_mismatch`), strict `403` cross-customer `access_denied` with zero PII leakage, `order_not_found` reporting, missing-product catalog guard, HTTP `500` sanitized error envelope, explicit `https://care-frontend-five.vercel.app` CORS in code and `render.yaml` |
| Anna Executa Parity | [adapter.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/adapter.py) | Switched to `resolve_order_for_customer()`, detects explicit/message `order_id` conflicts, passes `order_resolution` metadata to `create_dynamic_ticket()`, preserves JSON-RPC stderr/stdout isolation and all 42 Anna tests |
| Frontend API & UI | [api.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/lib/api.ts), [page.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/page.tsx), [ChatInput.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/components/ChatInput.tsx), [DecisionView.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/components/DecisionView.tsx), [LoadingFlow.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/components/LoadingFlow.tsx) | Removed silent `getMockResponse()` fallback; added `CareApiError` (`timeout`, `network`, `http`, `invalid_response`, `config`), 15s `AbortController` timeout, schema validation, explicit opt-in non-prod `isDemoMockEnabled()`, Retry & Edit preserving `text`/`email`/`orderId`, optional `#care-order-id-input`, removed fake random latency in favor of real `processing_time_ms`, clarified simulated action status banners, resolved all ESLint errors |
| Verification Suites | [test_care_repairs.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/tests/test_care_repairs.py), [api.test.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/tests/api.test.ts), [package.json](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/package.json), [tsconfig.json](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/tsconfig.json) | Added backend unit, FastAPI acceptance (Scenarios 1–8), CORS, crash sanitization, Anna parity tests, and Node `--test` frontend API error/mock-gate tests |

---

## 2. Error-Handling & Ownership Contract (`POST /process`)

| Condition | HTTP Status | Response `status` / `result_state` | Behavior |
| :--- | :--- | :--- | :--- |
| Valid order status / policy match | `200` | `completed` / `completed` or `simulated` | Returns verified decision, real `processing_time_ms`, non-PII `order_context` |
| Missing email and customer_id | `200` | `needs_info` / `needs_info` | Asks for identification (`decision_type="ask"`), never defaults to demo `C001` |
| Unknown customer identity | `200` | `customer_not_found` / `needs_info` | Reports account could not be verified |
| Conflicting `email` and `customer_id` | `400` | `identity_mismatch` / `error` | Rejects identity mismatch cleanly |
| Invalid `order_id` syntax or >4000 char input / blank input | `400` | FastAPI HTTP error detail | Validates boundary cleanly |
| `request.order_id` conflicts with message order ID | `400` | `order_conflict` / `error` | Rejects ambiguous conflicting order IDs |
| Cross-customer `order_id` (`ORD-1001` by `C008`) | `403` | `access_denied` / `error` | Rejects without leaking owner name, email, product, or order status |
| Unknown explicit `order_id` (`ORD-9999`) | `200` | `order_not_found` / `needs_info` | Explicitly states `Order ORD-9999 was not found on your account` |
| Multiple candidate orders (`C008` without order ID) | `200` | `completed` / `needs_info` | Lists candidate order IDs (`ORD-1008, ORD-1014`) via `ask` rather than guessing |
| Unhandled server/pipeline error | `500` | `error` / `error` | Sanitizes response (`Internal processing error`), no traceback or host paths leaked |
