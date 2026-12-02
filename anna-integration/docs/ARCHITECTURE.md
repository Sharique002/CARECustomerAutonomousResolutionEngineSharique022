# CARE × Anna Integration Architecture

## Overview

The CARE × Anna integration exposes CARE (Customer Autonomous Resolution Engine) to Anna AI via an official **Anna Python Executa** (`tool-dev-care-support`) and an accompanying **Anna App** manifest/bundle (`schema: 4`).

CARE remains independently executable via its existing CLI (`main.py`, `demo.py`), FastAPI server (`server.py`), and Next.js frontend (`frontend/`). All Anna-specific protocol handling and adapters live inside `anna-integration/`.

## Layered Request Flow

```
Anna AI / Anna App UI (bundle/app.js)
  │
  ▼  JSON-RPC 2.0 over stdio (LF-delimited UTF-8)
Official Anna Python Executa (executas/care_support/main.py)
  ├─ initialize  ──► v2 capability handshake (protocolVersion: "2.0")
  ├─ describe    ──► MANIFEST (tool-dev-care-support, tool: care_support)
  ├─ health      ──► check_readiness() (process liveness vs CARE imports/data)
  └─ invoke      ──► process_care_support()
                       │
                       ▼
CARE Integration Adapter (executas/care_support/adapter.py)
  ├─ schemas.validate_care_support_input()
  ├─ CARE utils.input_parser.parse_user_input()
  ├─ CARE utils.dynamic_helpers (validate_user_input, customer/order lookup, ticket creation)
  ├─ CARE agent.brain.AgentBrain (Observe → Reason → Act → Reflect)
  ├─ CARE decision_engine.DecisionEngine + FraudDetector
  ├─ CARE tools.{customer, order, product, actions} (deepcopy-isolated, truthful statuses)
  └─ CARE utils.result_formatter.ResultFormatter + Logger(stream=sys.stderr)
                       │
                       ▼
Structured Anna InvokeResult (JSON-RPC result on stdout; logs isolated to stderr + logs/audit_log.jsonl)
```

## Component Responsibilities

- `anna-integration/executas/care_support/main.py`: Long-running stdio JSON-RPC 2.0 loop (`for raw_line in in_stream:`). Configures UTF-8 LF-only I/O, captures protocol `stdout`, and redirects `sys.stdout` to `sys.stderr` so no diagnostic output can corrupt JSON-RPC framing.
- `anna-integration/executas/care_support/manifest.py`: Declares `MANIFEST` for `tool-dev-care-support` and the `care_support` tool schema (`message` required; `customer_email`, `customer_id`, `order_id` optional) with truthful capability and simulation disclosures.
- `anna-integration/executas/care_support/schemas.py`: Validates input arguments, sanitizes action summaries and fraud details to avoid unnecessary PII exposure, and builds `InvokeResult` envelopes (`{success, data, error, duration_ms}`).
- `anna-integration/executas/care_support/errors.py`: Defines JSON-RPC 2.0 codes (`-32700`, `-32600`, `-32601`, `-32602`, `-32603`) and structured CARE domain error codes (`VALIDATION_ERROR`, `INVALID_IDENTITY`, `UNKNOWN_CUSTOMER`, `ORDER_NOT_FOUND`, `CARE_UNAVAILABLE`, `ACTION_EXECUTION_FAILED`, `INTERNAL_ERROR`).
- `anna-integration/executas/care_support/adapter.py`: Resolves data/root configuration cleanly via `utils.runtime_paths` (`CARE_DATA_DIR` / `CARE_PROJECT_ROOT` / `CARE_LOG_DIR`), verifies shared `care-engine` imports separately from dataset readiness, invokes CARE's pipeline, enforces identity/order authorization boundaries, and prevents failed actions from reporting completion.
- `anna-integration/manifest.json`, `app.json`, `bundle/`: Schema-4 Anna App wrapper (`slug: "care-customer-support"`, `bundled_executas`, `"tool_id": "bundled:care-support"`, `#care-order-id` UI field, and `anna.tools.list()` resolution) validated by `anna-app validate --strict`.

## Security & Truthfulness Boundaries

1. **No Silent Demo Fallback:** Missing identity returns a safe `ask_clarification` response; unknown or conflicting `customer_email`/`customer_id` fails safely with `UNKNOWN_CUSTOMER` or `INVALID_IDENTITY` and never falls back to `C001`.
2. **Cross-Customer Isolation:** Explicit `order_id` lookups verify `order["customer_id"] == customer_id`; callers cannot inspect another customer's order.
3. **PII Minimization:** Customer `email`, `phone`, `address`, `total_spent`, and `notes` are omitted from tool outputs.
4. **Truthful Business Action Reporting:** CARE does not connect to live payment, order-management, email, or ticketing APIs. Actions explicitly report `simulated`, `recommended`, `drafted`, `pending`, or `failed`.
5. **Stdout Isolation:** All CARE logs are routed to `sys.stderr` and appended to `logs/audit_log.jsonl`; only single-line JSON-RPC 2.0 frames appear on `stdout`.
