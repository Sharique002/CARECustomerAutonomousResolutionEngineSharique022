# ANNA_INTEGRATION_API — Protocol, Manifest & Contracts

## 1. JSON-RPC 2.0 Transport & Methods

- **Transport:** Line-delimited JSON-RPC 2.0 over `stdin` / `stdout` (UTF-8, LF `\n`, flushed per frame).
- **Diagnostics:** Written exclusively to `stderr` and `logs/audit_log.jsonl`.
- **Supported JSON-RPC Methods:**
  - `initialize` — v2 capability handshake (`protocolVersion: "2.0"`, `capabilities: {}`)
  - `describe` — Returns the Executa `MANIFEST` directly
  - `health` — Verifies process liveness, CARE root resolution, Python module imports, and JSON/Markdown data files
  - `invoke` — Executes `care_support` with `params.tool`, `params.arguments`, and optional `params.context`

## 2. Tool Manifest (`describe`)

- **Tool ID:** `tool-dev-care-support`
- **Version:** `1.0.0`
- **Tool Name:** `care_support`
- **Timeout:** `30` seconds

### Parameters

| Name | Type | Required | Description |
|---|---|---|---|
| `message` | `string` | `true` | Natural-language customer support message (1–10000 chars) |
| `customer_email` | `string` | `false` | Registered customer email address for verification |
| `customer_id` | `string` | `false` | Registered customer ID (e.g., `C001`) as an alternative or consistency check |
| `order_id` | `string` | `false` | Optional explicit order ID (e.g., `ORD-1001`) |

## 3. Output Schema (`invoke` -> `InvokeResult`)

### Success Envelope

```json
{
  "success": true,
  "data": {
    "ticket_id": "dynamic_20261202144426082059",
    "decision": "escalate",
    "confidence": 0.88,
    "confidence_reason": "Good confidence due to clear data and policy alignment",
    "confidence_breakdown": {
      "data_completeness": 1.0,
      "policy_clarity": 0.2,
      "risk_penalty": 0.0,
      "inference_penalty": 0.0
    },
    "policy_applied": "warranty_escalation_policy",
    "requires_escalation": true,
    "reason": "Defect claim outside return window. Warranty active - specialist review required.",
    "customer_message": "Defect claim outside return window. Warranty active - specialist review required.",
    "reasoning_steps": [
      "Issue type: defective",
      "Fraud score: 0.00",
      "Order: ORD-1001 (delivered)",
      "Return window expired 992 days ago but warranty active"
    ],
    "inferred": false,
    "actions": [
      {
        "action": "escalate",
        "success": true,
        "action_status": "recommended",
        "simulated": true,
        "order_id": "ORD-1001",
        "priority": "high",
        "recommended_queue": "human_agent",
        "requires_review": true,
        "note": "Human escalation recommended; no external ticketing system was contacted.",
        "reason": "Defect claim outside return window. Warranty active - specialist review required."
      }
    ],
    "action_status": "recommended",
    "simulated": true,
    "status": "escalation_required",
    "fraud_details": null,
    "order_context": {
      "order_id": "ORD-1001",
      "status": "delivered",
      "product_id": "P001",
      "inferred": false
    }
  },
  "error": null,
  "duration_ms": 30
}
```

### Action Status Values (Truthful Reporting)

| CARE Decision | `action_status` | Meaning |
|---|---|---|
| `refund` / `cancel` / `reject` | `simulated` | Policy outcome evaluated locally; no external payment or OMS transaction executed |
| `escalate` | `recommended` | Human specialist review recommended; no external ticketing system contacted |
| `reply` | `drafted` | Customer response drafted; no email/notification gateway invoked |
| `ask` / `ask_clarification` | `pending` | Clarification required from customer before proceeding |
| Action failure | `failed` | Propagated as `success: false` with `ACTION_EXECUTION_FAILED` |

## 4. Error Codes

### JSON-RPC 2.0 Protocol Errors

| Code | Condition |
|---|---|
| `-32700` | Malformed JSON line |
| `-32600` | Invalid JSON-RPC 2.0 request envelope |
| `-32601` | Unknown JSON-RPC method or unknown `params.tool` |
| `-32602` | Invalid `params`, `params.arguments`, or `params.context` shape |
| `-32603` | Unexpected internal Executa error |

### Domain / Tool-Level Error Codes (`InvokeResult.success = false`)

| Error Code | Condition |
|---|---|
| `VALIDATION_ERROR` | Empty/non-string/overlong `message`, unknown argument keys, invalid `order_id` syntax |
| `INVALID_IDENTITY` | Invalid `customer_email` or `customer_id` format, or mismatch when both are supplied |
| `UNKNOWN_CUSTOMER` | Provided email or customer ID does not match any CARE customer (no demo substitution) |
| `ORDER_NOT_FOUND` | Explicitly requested `order_id` does not exist or does not belong to the verified customer |
| `CARE_UNAVAILABLE` | CARE modules or required `data/*` files cannot be loaded |
| `ACTION_EXECUTION_FAILED` | CARE `AgentBrain` or `execute_action` reported failure |
| `INTERNAL_ERROR` | Sanitized catch-all for unexpected runtime exceptions |

## 5. Additional Request & Response Examples

### Health Check

Request:
```json
{"jsonrpc":"2.0","id":1,"method":"health"}
```

Response:
```json
{"jsonrpc":"2.0","id":1,"result":{"status":"ready","message":"CARE engine and datasets verified.","details":{"process":"alive","care_root_found":true,"imports_ok":true,"data_files_ok":true,"data_files":{"customers.json":true,"orders.json":true,"products.json":true,"knowledge-base.md":true}}}}
```

### Unknown Customer (No Demo Substitution)

Request:
```json
{"jsonrpc":"2.0","id":2,"method":"invoke","params":{"tool":"care_support","arguments":{"message":"I want a refund","customer_email":"notreal@example.com"}}}
```

Response:
```json
{"jsonrpc":"2.0","id":2,"result":{"success":false,"data":{"error_code":"UNKNOWN_CUSTOMER","status":"unknown_customer","requires_escalation":false},"error":"[UNKNOWN_CUSTOMER] No matching customer account was found for the provided identity.","duration_ms":15}}
```

### Missing Identity (Safe Clarification)

Request:
```json
{"jsonrpc":"2.0","id":3,"method":"invoke","params":{"tool":"care_support","arguments":{"message":"My headphones stopped working. Can I get a refund?"}}}
```

Response (`result`):
```json
{
  "success": true,
  "data": {
    "ticket_id": null,
    "decision": "ask_clarification",
    "confidence": 0.5,
    "policy_applied": "identity_validation",
    "requires_escalation": false,
    "reason": "Customer identification (customer_email or customer_id) is required to verify your account and look up your order.",
    "action_status": "pending",
    "simulated": true,
    "status": "clarification_required"
  },
  "error": null
}
```
