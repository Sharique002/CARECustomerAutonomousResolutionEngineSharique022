# ANNA_INTEGRATION_ARCHITECTURE — CARE × Anna AI

## 1. Architectural Overview

The CARE × Anna integration adds **Anna AI** as a modular interface on top of the existing **CARE (Customer Autonomous Resolution Engine)** codebase without duplicating decision logic or modifying CARE's independent CLI, FastAPI REST server, or Next.js frontend.

```
Anna AI Host / Anna App UI (`anna-integration/bundle/app.js`)
  │
  │  JSON-RPC 2.0 over stdio (UTF-8, LF-delimited, no Content-Length headers)
  ▼
Official Anna Python Executa (`anna-integration/executas/care_support/main.py`)
  ├── initialize  ──► Protocol v2.0 capability handshake
  ├── describe    ──► MANIFEST (`tool-dev-care-support`, tool `care_support`)
  ├── health      ──► check_readiness() (process liveness vs CARE readiness)
  └── invoke      ──► process_care_support()
                        │
                        ▼
CARE Integration Adapter (`anna-integration/executas/care_support/adapter.py`)
  ├── schemas.validate_care_support_input()
  ├── utils.input_parser.parse_user_input()
  ├── utils.dynamic_helpers.validate_user_input() / get_customer_*() / find_relevant_order()
  ├── agent.brain.AgentBrain(Logger(stream=sys.stderr))
  │     ├── Observe: tools.{customer, order, product} (with retry & deepcopy isolation)
  │     ├── Reason:  decision_engine.DecisionEngine + FraudDetector
  │     ├── Act:     tools.actions.execute_action (truthful simulated/recommended/drafted/pending)
  │     └── Reflect: action failure propagation & audit logging (`logs/audit_log.jsonl`)
  └── utils.result_formatter.ResultFormatter.format_result()
                        │
                        ▼
PII-Minimized Structured InvokeResult (`{success, data, error, duration_ms}`)
```

## 2. Component Responsibilities

| Component | Location | Responsibility |
|---|---|---|
| Executa Entry Point | `anna-integration/executas/care_support/main.py` | Long-running `stdin` JSON-RPC 2.0 loop, signal handling (`SIGINT`/`SIGTERM`), `stdout` protocol isolation (`sys.stdout = sys.stderr`), LF framing |
| Tool Manifest | `anna-integration/executas/care_support/manifest.py` | Official Anna `describe` payload (`tool-dev-care-support`, `care_support` schema, limitations) |
| Schemas & Sanitization | `anna-integration/executas/care_support/schemas.py` | Strict input validation, PII stripping on actions/fraud summaries, `InvokeResult` builders |
| Error Contracts | `anna-integration/executas/care_support/errors.py` | JSON-RPC error codes and structured domain error codes |
| CARE Adapter | `anna-integration/executas/care_support/adapter.py` | Root resolution, module/dataset readiness checks, CARE pipeline orchestration, explicit missing-identity / missing-order / missing-product handling |
| Anna App Wrapper | `anna-integration/manifest.json`, `app.json`, `bundle/` | Official schema-4 Anna App manifest and static SPA bundle validated by `anna-app validate --strict` |
| CARE Core (Reused) | `decision_engine.py`, `agent/brain.py`, `tools/*.py`, `utils/*.py`, `data/*` | Existing CARE parsing, customer/order/product lookup, policy evaluation, fraud scoring, confidence breakdown, and audit trail |

## 3. Request Lifecycle

1. **Host Spawn & Handshake:** Anna spawns `tool-dev-care-support` via `uv run --project executas/care_support tool-dev-care-support`, negotiates `initialize` (`protocolVersion: "2.0"`), and caches `describe`.
2. **Readiness Check (`health`):** `check_readiness()` checks CARE root discovery, core module imports, and JSON/Markdown dataset readability (`customers.json`, `orders.json`, `products.json`, `knowledge-base.md`), returning `status: "ready"` or `"error"` without exposing env vars or PII.
3. **Validation (`schemas.py`):** `validate_care_support_input()` verifies `arguments` is a `dict` with allowed keys (`message`, `customer_email`, `customer_id`, `order_id`), non-empty `message` (`<= 10000` chars), and valid email/ID syntax.
4. **Identity & Order Resolution:**
   - Missing both `customer_email` and `customer_id` returns a safe `ask_clarification` result (`identity_validation`, `action_status: "pending"`) instead of substituting a demo account.
   - Unknown or conflicting identities fail with `UNKNOWN_CUSTOMER` or `INVALID_IDENTITY`.
   - Orders are matched via `find_relevant_order()` using explicit `order_id` (verified to belong to the customer), `product_hint`, or controlled inference (with `inferred=True`). Missing product catalog entries trigger safe `ask_clarification` (`product_validation`, `requires_escalation: True`).
5. **CARE Brain & Decision Engine:** `AgentBrain` executes Observe → Reason → Act → Reflect, propagating any tool or action failure truthfully.
6. **Formatting & Response:** `ResultFormatter` combines `DecisionEngine` confidence/policy/reasoning with `ConfidenceCalculator` breakdown, and `adapter.py` returns a PII-minimized `InvokeResult`.

## 4. Error Handling & Stdout Isolation

- **Protocol-level errors** (malformed JSON `-32700`, invalid JSON-RPC `-32600`, unknown method/tool `-32601`, invalid params `-32602`, unhandled server failure `-32603`) emit JSON-RPC 2.0 `error` frames preserving `id`.
- **Tool/domain errors** (`VALIDATION_ERROR`, `INVALID_IDENTITY`, `UNKNOWN_CUSTOMER`, `ORDER_NOT_FOUND`, `CARE_UNAVAILABLE`, `ACTION_EXECUTION_FAILED`, `INTERNAL_ERROR`) return `InvokeResult` with `success: false`, structured `data.error_code`, and `error: "[CODE] message"` without terminating the Executa subprocess.
- **Stdout isolation:** `main.py` captures the UTF-8 LF `stdout` handle for JSON-RPC frames and redirects `sys.stdout = sys.stderr`, while `adapter.py` initializes `Logger(stream=sys.stderr)`. Audit records persist to `logs/audit_log.jsonl`, and console diagnostics go strictly to `stderr`.

## 5. Security Boundaries

- **No silent demo fallback** in either `care_support` or `server.py`.
- **Cross-customer isolation** enforced on explicit `order_id` lookups.
- **Data immutability** enforced via `copy.deepcopy()` in `tools/{customer,order,product}.py` and `utils/dynamic_helpers.py`.
- **PII minimization:** Customer `email`, `phone`, `address`, `total_spent`, and `notes` are withheld from `care_support` responses and `tools/actions.py` outputs.
- **CORS restriction:** `server.py` defaults to explicit localhost dev origins (`CARE_CORS_ORIGINS` override) with `allow_credentials=False` instead of wildcard `*` + credentials.
- **Truthful action status:** Simulated evaluations never claim external payments, shipments, emails, or CRM assignments occurred.
