# BUG_AUDIT_AND_FIX_REPORT — CARE Codebase Audit & Remediation

All bugs below were verified and reproduced directly against the baseline CARE codebase (`0a23fa1`) before implementing fixes, and verified with automated regression tests afterward.

## Fixed Defects

### BUG-001: Silent Demo Customer Substitution (`server.py`)
- **Affected Component:** `server.py` (`process_ticket`)
- **Incorrect Behavior:** When `email` or `customer_id` was omitted or did not match any customer, `server.py` silently fell back to `get_customer_by_id("C001")` (Alice Turner, VIP tier) and processed the request using Alice's account and orders. Also ignored `customer_id` if conflicting with `email`.
- **Root Cause:** Leftover hackathon fallback (`customer = get_customer_by_id("C001")`) and `if email: ... elif customer_id:` branching without consistency verification.
- **Fix:** Removed `C001` fallback completely. Missing identity returns safe `ask` (`status="needs_info"`, `policy_applied="identity_validation"`); unknown/conflicting identity returns safe `ask` (`status="customer_not_found"`). Updated `validate_user_input()` in `utils/dynamic_helpers.py` to verify both `email` and `customer_id` resolve to the same account when both are provided.
- **Regression Tests:** `tests/test_regression.py::test_existing_fastapi_server_endpoints`, `tests/test_safety.py::test_missing_identity_never_substitutes_demo_customer`, `tests/test_safety.py::test_unknown_customer_never_substitutes_demo_customer`.

### BUG-002: `AgentBrain.process_ticket()` Dropped `reason`, `reasoning_steps`, `error`, and `fraud_details`
- **Affected Component:** `agent/brain.py` (`AgentBrain.process_ticket`, `_reason`)
- **Incorrect Behavior:** The dict returned by `AgentBrain.process_ticket()` omitted `reason`, `reasoning_steps`, `error`, `issue_type`, `customer_tier`, `order_status`, and `fraud_details`. As a result, `ResultFormatter` received empty `reasoning_steps`, `_enforce_safety_rules` overwrote real `DecisionEngine` reasons with generic text, `server.py` always returned `fraud_details: null`, and `main.py` batch mode logged `"Unknown failure"` in `logs/failed_cases_log.json`.
- **Root Cause:** `process_ticket()` constructed a partial summary dict without forwarding key `DecisionOutput` and `context["error"]` fields.
- **Fix:** Included `reason`, `reasoning_steps`, `issue_type`, `customer_tier`, `order_status`, `fraud_details`, and `error` in `AgentBrain.process_ticket()` output, and updated `main.py::process_predefined_tickets()` to log the actual error string to `FailureTracker`.
- **Regression Tests:** `tests/test_regression.py::test_existing_fastapi_server_endpoints`, `tests/test_regression.py::test_predefined_tickets_regression`.

### BUG-003: Failed / Unsupported Actions Masked as Completed & Misrepresented Business Operations
- **Affected Component:** `agent/brain.py` (`_act`), `tools/actions.py` (`execute_action`, `_execute_*`)
- **Incorrect Behavior:**
  1. `execute_action` returned `{"status": "failed"}` (without `"success": False`) for `ask`, `ask_clarification`, and `reject`, and `AgentBrain._act()` evaluated `action_result.get("success", True)` -> falsely logging `"success": True` and completing tickets.
  2. `_execute_refund`, `_execute_cancel`, `_execute_escalate`, `_execute_reply` crashed with `AttributeError` if `customer` or `order` was `None`, and read `order.get("id")` / `ticket.get("id")` (missing `order_id` / `ticket_id` fallbacks, yielding `None`).
  3. `_execute_cancel` falsely returned `"reship_initiated": True`; `_execute_refund` silently applied a 10% reduction for `low` priority; `_execute_reply` appended `"We're pleased to offer a partial refund as compensation."` whenever `"refund"` appeared in `reason` (including `refund_status` confirmations); `_execute_escalate` claimed `"assigned_to": "human_agent"`; no truthful simulation status was returned.
- **Root Cause:** Incomplete action dispatch table, missing `None` guards, missing failure propagation in `_act()`, and simulated outputs phrased as executed real-world transactions.
- **Fix:** Added explicit handlers for `ask`, `ask_clarification`, and `reject`; required verified `order_id` for `refund` and `cancel`; added truthful `action_status` (`simulated`, `recommended`, `drafted`, `pending`, `failed`) and `simulated: True`; fixed `reship_initiated: False`, full refund evaluation amount, drafted reply text, and `assigned_to: None`; propagated action failures in `AgentBrain._act()` to `context["error"]` and `status="failed"`.
- **Regression Tests:** `tests/test_error_handling.py::test_failed_action_never_reports_success`, `tests/test_safety.py::test_simulated_action_statuses_are_truthful`.

### BUG-004: Missing `ticket_id` in Audit Logs (`"unknown"` / `null`)
- **Affected Component:** `agent/brain.py` (`_fetch_with_retry`, `_reason`, `_act`), `main.py`
- **Incorrect Behavior:** Predefined tickets in `data/tickets.json` use key `"ticket_id"` rather than `"id"`, causing `TOOL_CALL`, `REASONING`, and `ACTION` entries in `logs/audit_log.jsonl` to record `"ticket_id": "unknown"` or `null`. `main.py` also printed `Audit Log: logs/audit_log.json` instead of `logs/audit_log.jsonl`.
- **Root Cause:** Lookups used `ticket.get("id")` without falling back to `ticket.get("ticket_id")`.
- **Fix:** Standardized `execution_id = ticket.get("id") or ticket.get("ticket_id") or "unknown"` across `AgentBrain` and corrected the printed path in `main.py`.
- **Regression Tests:** `tests/test_regression.py::test_predefined_tickets_regression`.

### BUG-005: `DecisionEngine` Priority Ordering, Fraud Bypass, `None` Crashes & False Confirmations
- **Affected Component:** `decision_engine.py` (`FraudDetector`, `DecisionEngine.process_ticket`)
- **Incorrect Behavior:**
  1. `'inquiry' in issue` ran before `'shipping' in issue`, causing `shipping_inquiry` (including `TKT-010`) to hit `knowledge_base_inquiry` instead of `shipping_status_check`.
  2. Priority 1 (`damaged`), Priority 2 (`inquiry`), and Priority 3 (`shipping`) ran before `fraud_detector.detect_fraud()`, allowing natural-language social-engineering requests parsed as `inquiry` to bypass fraud detection.
  3. Fraud threshold used `> 0.50` instead of `>= 0.50`, missing exact `0.50` threat scores (e.g., `lawyer` + `lawyer will`).
  4. Priority 1 (`damaged`) ran before order validation, approving a refund with `order=None`.
  5. `change_of_mind` with `return_deadline=None` raised `TypeError: bad operand type for abs(): 'NoneType'`.
  6. Expired `defective` with `warranty_months=0` fell through to generic `ask_clarification`.
  7. Generic `'refund' in issue` falsely replied `"Refund confirmed. Refund will appear in 5-7 business days."` even when `order.refund_status` was `None`.
- **Root Cause:** Substring checks ordered from broad to specific, fraud check placed mid-function, strict `>` threshold, unguarded `abs(days_left)`, and missing branch separation for `refund_status` vs unconfirmed `refund`.
- **Fix:** Moved fraud detection before priority branches with `>= 0.50` threshold; checked `shipping`/`transit` before `inquiry`; required verified order before `damaged` refund; handled `days_left is None` safely across `wrong_item`, `defective`, and `change_of_mind`; handled expired zero-warranty defects cleanly; separated `refund_status` from generic `refund` clarification.
- **Regression Tests:** `tests/test_regression.py::test_decision_engine_bug_regressions`, `tests/test_safety.py::test_fraud_social_engineering_and_threats_detected`.

### BUG-006: Shared Mutable Data & Incorrect Order Product Fallback
- **Affected Component:** `tools/{customer,order,product}.py`, `utils/dynamic_helpers.py`
- **Incorrect Behavior:**
  1. Module-level `customers`, `orders`, and `products` lists returned mutable dict references; mutating a returned object corrupted global in-memory state for subsequent requests.
  2. Email matching was case-sensitive; `None` dates or `notes` caused `AttributeError`/`TypeError`.
  3. `find_relevant_order()` silently fell back to an unrelated delivered product when `product_hint` matched nothing, and returned `inferred=False` when guessing the latest delivered order without a hint.
- **Root Cause:** Direct reference returns instead of deep copies and missing early return when a requested `product_hint` or `explicit_order_id` had no match.
- **Fix:** Returned `copy.deepcopy()` copies across `tools/*` and `utils/dynamic_helpers.py`; added safe `None`/ISO-date/case-insensitive handling; enforced strict no-substitution when `explicit_order_id` or `product_hint` is unmatched, and marked hintless inferred orders as `inferred=True`.
- **Regression Tests:** `tests/test_safety.py::test_shared_data_immutability`, `tests/test_care_adapter.py::test_customer_id_resolution_and_missing_order_fallback`.

### BUG-007: `ResultFormatter`, `ConfidenceCalculator`, `InputParser`, and `Logger` Defects
- **Affected Components:** `utils/result_formatter.py`, `utils/confidence_calculator.py`, `utils/input_parser.py`, `utils/logger.py`
- **Incorrect Behavior:**
  1. `ResultFormatter` discarded `DecisionEngine.confidence`, passed `order.get("return_deadline")` string into `DecisionExplainer`'s `return_window_days: int` parameter, and could downgrade fraud `escalate` decisions to `ask_clarification` on short inferred messages.
  2. `Logger` always printed to `sys.stdout` without thread synchronization, risking JSON-RPC corruption and interleaved JSONL lines during concurrent `asyncio.gather()`.
  3. `InputParser` misclassified `"shipping issue"` as `"defective"` and `"As a premium member I need an immediate refund"` as `"inquiry"`, and did not extract `ORD-\d+` hints.
- **Root Cause:** Decoupled confidence override, unguarded parameter pass-through, unconditional `print()`, and keyword ordering.
- **Fix:** Preserved `DecisionEngine` confidence (with inference penalty when inferred) and kept `confidence_reason` synchronized; fixed `return_window_days` argument; protected escalations from `ask_clarification` downgrade; added `stream` & `quiet` + `threading.Lock()` to `Logger`; updated `InputParser` ordering and added `order_id_hint` extraction.
- **Regression Tests:** `tests/test_protocol.py::test_multiple_sequential_requests_long_running_and_stdout_isolation`, `tests/test_care_adapter.py`, `tests/test_regression.py`.

### BUG-008: Wildcard CORS Configuration (`server.py`)
- **Affected Component:** `server.py`
- **Incorrect Behavior:** `allow_origins=["*"]` combined with `allow_credentials=True` and wildcard methods/headers.
- **Fix:** Replaced with configurable `CARE_CORS_ORIGINS` (defaulting to local Next.js and Anna Dev origins), `allow_credentials=False`, and explicit `GET`/`POST`/`OPTIONS` methods.

### BUG-009: `resolve_care_root` Fallback Masking Invalid Override (`anna-integration/executas/care_support/adapter.py`)
- **Affected Component:** `adapter.py` (`resolve_care_root`)
- **Incorrect Behavior:** Discovered by `test_care_import_and_data_readiness_failure`: when an invalid `care_root_override` was supplied, `resolve_care_root` continued searching `cwd` and ancestor directories, masking the readiness failure.
- **Fix:** When `override` or `CARE_PROJECT_ROOT` is explicitly specified, `resolve_care_root` checks only that path and returns `None` if invalid.
- **Regression Test:** `tests/test_error_handling.py::test_care_import_and_data_readiness_failure`.

### BUG-010: `DecisionEngine` Priority 4/6 Ordering Shadowed `refund_status` & VIP Rules Triggered on Greetings (`decision_engine.py`, `utils/input_parser.py`)
- **Affected Component:** `decision_engine.py` (`DecisionEngine.process_ticket`), `utils/input_parser.py` (`parse_user_input`)
- **Incorrect Behavior:**
  1. `refund_status` inquiries matched Priority 4 (`product["registered"]` -> `reject` `"Used/registered item"`) before reaching `refund_status` evaluation (e.g., `henry.marsh@email.com` asking `"What is my refund status?"` for `ORD-1008`).
  2. VIP (`customer.tier == "vip"`) and pre-approved (`customer.pre_approved`) customers sending bare greetings (`"hi"`) or ambiguous messages matched Priority 6 (`approve_vip` `"VIP / pre-approved automatic approval"`) -> approving a simulated `refund` instead of asking for clarification.
  3. Unreturnable products (`product.returnable is False`) in `change_of_mind` were not explicitly rejected before window checks, and conflicting intents (`"should I cancel or return..."`) were misrouted.
- **Root Cause:** Broad Priority 4 (`registered`) and Priority 6 (`vip` / `pre_approved`) branches ran before `refund_status` / clarification guards and did not verify a specific return/refund intent or return reason.
- **Fix:** Moved `refund_status` evaluation ahead of Priority 4 and Priority 6; added an early clarification branch (`clarification` / `ask` / `other`); gated Priority 4 (`registered`) on explicit return/refund claim terms and gated Priority 6 / Priority 4 VIP overrides on explicit return/defect reasons; enforced `product.returnable is False` rejection in `change_of_mind`; improved `parse_user_input` for pure greetings and explicit conflicting intents while preserving normal cancellations (`TKT-012`).
- **Regression Tests:** `tests/test_decision_engine_audit_regressions.py` (`10` audit regression cases).

### BUG-011: Stale Executable Actions & Inconsistent `action_status` After `ask_clarification` Downgrade (`utils/result_formatter.py`)
- **Affected Component:** `utils/result_formatter.py` (`ResultFormatter.format_result`, `_derive_action_status`)
- **Incorrect Behavior:** When `ResultFormatter` downgraded an inferred low-confidence `refund`/`cancel`/`reject`/`reply` decision to `ask_clarification`, it changed `decision_type` but preserved stale `actions` (such as `refund` or `reply`) and left `action_status` as `"simulated"` or `"drafted"` instead of `"pending"`, while also leaving `policy_applied` from the pre-downgrade branch.
- **Root Cause:** Confidence downgrade mutated `decision` metadata without replacing `actions` via `execute_action` or updating `_derive_action_status` / `policy_applied` / `requires_escalation`.
- **Fix:** Synchronized downgrades in `ResultFormatter.format_result()` by replacing stale non-escalation `actions` with a `pending` `ask_clarification` entry from `tools.actions.execute_action`, updating `policy_applied = "standard_policy"`, `requires_escalation = False`, and ensuring `_derive_action_status` returns `"pending"` for all `ask` / `ask_clarification` decisions.
- **Regression Tests:** `tests/test_decision_engine_audit_regressions.py::test_low_confidence_inferred_refund_clears_stale_refund_actions`, `test_low_confidence_inferred_reply_clears_stale_reply_actions`, `test_escalation_with_low_confidence_preserved`.

### BUG-012: Anna App Manifest Schema & Executa Reference Gaps (`anna-integration/app.json`, `manifest.json`, `executa.json`, `bundle/*`)
- **Affected Components:** `anna-integration/app.json`, `manifest.json`, `executas/care_support/executa.json`, `bundle/index.html`, `bundle/app.js`, `executas/care_support/main.py`
- **Incorrect Behavior:** `app.json` lacked required `slug`, `version`, and `bundled_executas`; `manifest.json` hardcoded dev-only `tool-dev-care-support` instead of `bundled:care-support` and referenced nonexistent `dev.fixtures: ["fixtures/*.jsonl"]`; `executa.json` lacked `distribution` / `manifest_file`; the bundle UI lacked an `order_id` field (`#care-order-id`) and dynamic tool discovery (`anna.tools.list`); and JSON-RPC frames with invalid `jsonrpc` or `method` lacking `id` emitted error responses instead of observing notification silence.
- **Fix:** Updated `app.json`, `manifest.json`, `executa.json`, created `protocol_manifest.json`, added `#care-order-id` and `resolveToolId()` in `bundle/`, ignored generated `anna-tool-ids.js` in `.gitignore`, and suppressed responses on invalid requests without `id` in `main.py`.
- **Regression Tests:** `tests/test_manifest.py`, `tests/test_protocol.py`.

### BUG-013: Standalone Executa Wheel Omitted `care-engine` Modules & Assumed Monorepo `data/` Layout (`pyproject.toml`, `utils/runtime_paths.py`, `tools/*`, `adapter.py`)
- **Affected Components:** Root `pyproject.toml`, `agent`/`tools`/`utils` packages, `utils/runtime_paths.py`, `executas/care_support/{pyproject.toml,adapter.py}`
- **Incorrect Behavior:** Building a wheel for `executas/care_support` excluded `decision_engine`, `agent`, `tools`, and `utils`, failing with `CARE_UNAVAILABLE` when installed outside the `CARE-Agent` checkout; top-level JSON loads in `tools/*.py` also crashed on import if run without a monorepo `data/` directory.
- **Fix:** Added root `care-engine` package (`pyproject.toml` + `__init__.py` markers) excluding `data/*.json` customer PII, implemented explicit path resolution (`CARE_DATA_DIR`, `CARE_PROJECT_ROOT`, `CARE_LOG_DIR`) in `utils/runtime_paths.py`, made dataset loads non-crashing on import, and declared `care-engine>=1.0.0` in `executas/care_support/pyproject.toml`.
- **Regression Test:** `tests/test_packaging.py::test_wheel_excludes_customer_data_and_runs_isolated_outside_repo`.

## Known Remaining Limitations (Not Modified by Design)

1. **Simulated Business Execution:** `data/*.json` is a static local dataset (`10` customers, `15` orders, `8` products, `20` predefined tickets). No live payment gateway, order management system, email provider, or CRM is integrated; actions are truthfully reported as `simulated`, `recommended`, `drafted`, or `pending`.
2. **Predefined Dataset Cross-References Preserved:** Some records in `data/orders.json` / `data/tickets.json` contain intentional/original hackathon mismatches (e.g., `TKT-003` mentions "Coffee maker" while `ORD-1003` references `P003` Running Shoes; `TKT-008` mentions "Lamp" while `ORD-1008` references `P007` Phone Case; `TKT-005` mentions "bluetooth speakers" while `ORD-1005` references `P008` Wireless Mouse). Per directive Section 15 ("Preserve: Existing data files"), `data/*.json` was not modified.
3. **Frontend Mock Fallback:** `frontend/app/page.tsx` retains `getMockResponse()` when the FastAPI backend is unreachable (`catch` block), preserving original offline demo behavior.
4. **Frontend UI Latency Animation:** `frontend/components/DecisionView.tsx` retains `useSimulatedLatency()` display for existing UI parity; it was left untouched as no frontend edits were required.
