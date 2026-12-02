"""Official Anna Executa manifest for the CARE care_support plugin."""

from __future__ import annotations

from typing import Any, Dict

TOOL_ID = "tool-dev-care-support"
PLUGIN_VERSION = "1.0.0"

TOOL_CAPABILITIES = [
    "natural_language_ticket_parsing",
    "verified_customer_and_order_lookup",
    "deterministic_return_warranty_and_cancellation_policy_evaluation",
    "fraud_and_tier_mismatch_detection",
    "confidence_breakdown_and_reasoning_steps",
    "truthful_simulated_action_evaluation",
]

KNOWN_LIMITATIONS = [
    "Evaluates requests against CARE's local ShopWave JSON datasets rather than live merchant ERP/CRM databases.",
    "Financial refunds, order cancellations, customer emails, and ticket handoffs are simulated/drafted/recommended evaluations only; no external payment or ticketing APIs are invoked.",
    "Customer identification (customer_email or customer_id) is required for account/order verification; unknown accounts are never substituted with demo records.",
]

MANIFEST: Dict[str, Any] = {
    "name": TOOL_ID,
    "display_name": "CARE Customer Support",
    "version": PLUGIN_VERSION,
    "description": (
        "Deterministic customer support resolution engine (CARE). Verifies customer and order "
        "records, detects social-engineering/fraud indicators, applies return/warranty/cancellation "
        "policies, and returns explainable decisions with confidence scoring. Actions are evaluated "
        "truthfully as simulated, recommended, drafted, or pending without executing real financial "
        "or external ticketing transactions."
    ),
    "author": "Sharique",
    "license": "MIT",
    "category": "customer_support",
    "tools": [
        {
            "name": "care_support",
            "description": (
                "Process a customer support request through CARE's autonomous resolution engine. "
                "Requires a natural-language customer message and customer identification "
                "(customer_email or customer_id) to look up account and order records safely. "
                "Returns decision, confidence breakdown, applied policy, reasoning steps, "
                "customer-facing message, and truthful action_status (simulated/recommended/drafted/pending)."
            ),
            "timeout": 30,
            "streaming": False,
            "parameters": [
                {
                    "name": "message",
                    "type": "string",
                    "description": "Customer support request in natural language.",
                    "required": True,
                },
                {
                    "name": "customer_email",
                    "type": "string",
                    "description": "Registered customer email address for account verification.",
                    "required": False,
                },
                {
                    "name": "customer_id",
                    "type": "string",
                    "description": "Registered customer ID (e.g., C001) as an alternative or consistency check with customer_email.",
                    "required": False,
                },
                {
                    "name": "order_id",
                    "type": "string",
                    "description": "Optional explicit order ID (e.g., ORD-1001) when referencing a specific order.",
                    "required": False,
                },
            ],
        }
    ],
    "runtime": {
        "type": "uv",
        "min_version": "0.1.0",
    },
}
