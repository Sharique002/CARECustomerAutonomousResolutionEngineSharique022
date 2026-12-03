# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Dynamic Ticket Helpers
# Description: Identity verification, order resolution, and ticket building
# =========================================================

import copy
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from tools.customer import get_customer, get_customer_by_id as _tool_get_customer_by_id
from tools.product import get_product as _tool_get_product
from utils.runtime_paths import load_json_dataset


def get_customer_by_email(email: str) -> Optional[Dict[str, Any]]:
    if not email:
        return None
    return get_customer(email)


def get_customer_by_id(customer_id: str) -> Optional[Dict[str, Any]]:
    if not customer_id:
        return None
    return _tool_get_customer_by_id(customer_id)


def resolve_order_for_customer(
    customer_id: str,
    product_hint: Optional[str] = None,
    allow_inference: bool = True,
    explicit_order_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resolve an order strictly within the verified customer's ownership boundary.

    Returns a dict containing:
    - order: deep-copied order dict or None
    - inferred: bool (True only when controlled single-order inference occurred)
    - status: 'matched' | 'unknown_order' | 'unauthorized_order' | 'multiple_orders'
              | 'product_mismatch' | 'no_orders' | 'inference_disabled' | 'missing_customer'
    - candidate_order_ids: safe list of this verified customer's own order IDs when ambiguous
    - missing_info: structured clarification hint when order is None
    """
    if not customer_id:
        return {
            "order": None,
            "inferred": False,
            "status": "missing_customer",
            "candidate_order_ids": [],
            "missing_info": "customer_identity",
        }

    orders = load_json_dataset("orders.json", required=True)
    customer_orders = [
        order for order in orders if order.get("customer_id") == customer_id
    ]

    if explicit_order_id:
        target = explicit_order_id.strip().upper()
        for order in customer_orders:
            oid = (order.get("order_id") or order.get("id") or "").upper()
            if oid == target:
                return {
                    "order": copy.deepcopy(order),
                    "inferred": False,
                    "status": "matched",
                    "candidate_order_ids": [oid],
                    "missing_info": None,
                }

        # Check whether the order belongs to a different customer without leaking details
        exists_for_other = any(
            (order.get("order_id") or order.get("id") or "").upper() == target
            for order in orders
        )
        return {
            "order": None,
            "inferred": False,
            "status": "unauthorized_order" if exists_for_other else "unknown_order",
            "candidate_order_ids": [],
            "missing_info": "valid_owned_order_id",
        }

    if not customer_orders:
        return {
            "order": None,
            "inferred": False,
            "status": "no_orders",
            "candidate_order_ids": [],
            "missing_info": "order_id",
        }

    if product_hint:
        matching_orders = _filter_orders_by_product(customer_orders, product_hint)
        if len(matching_orders) == 1:
            oid = matching_orders[0].get("order_id") or matching_orders[0].get("id")
            return {
                "order": copy.deepcopy(matching_orders[0]),
                "inferred": False,
                "status": "matched",
                "candidate_order_ids": [oid] if oid else [],
                "missing_info": None,
            }
        if len(matching_orders) > 1:
            cand_ids = [
                str(o.get("order_id") or o.get("id"))
                for o in matching_orders
                if o.get("order_id") or o.get("id")
            ]
            return {
                "order": None,
                "inferred": False,
                "status": "multiple_orders",
                "candidate_order_ids": cand_ids,
                "missing_info": "order_selection",
            }
        return {
            "order": None,
            "inferred": False,
            "status": "product_mismatch",
            "candidate_order_ids": [],
            "missing_info": "matching_order_for_product",
        }

    if not allow_inference:
        return {
            "order": None,
            "inferred": False,
            "status": "inference_disabled",
            "candidate_order_ids": [],
            "missing_info": "order_id",
        }

    # Never guess among multiple candidate orders without an explicit order ID or product hint
    if len(customer_orders) > 1:
        cand_ids = [
            str(o.get("order_id") or o.get("id"))
            for o in customer_orders
            if o.get("order_id") or o.get("id")
        ]
        return {
            "order": None,
            "inferred": False,
            "status": "multiple_orders",
            "candidate_order_ids": cand_ids,
            "missing_info": "order_selection",
        }

    return {
        "order": copy.deepcopy(customer_orders[0]),
        "inferred": True,
        "status": "matched",
        "candidate_order_ids": [
            str(customer_orders[0].get("order_id") or customer_orders[0].get("id"))
        ],
        "missing_info": None,
    }


def find_relevant_order(
    customer_id: str,
    product_hint: Optional[str] = None,
    prefer_recent: bool = True,
    allow_inference: bool = True,
    explicit_order_id: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Backward-compatible wrapper around `resolve_order_for_customer`."""
    try:
        resolved = resolve_order_for_customer(
            customer_id=customer_id,
            product_hint=product_hint,
            allow_inference=allow_inference,
            explicit_order_id=explicit_order_id,
        )
        return resolved["order"], bool(resolved["inferred"])
    except Exception:
        return None, False


def _filter_orders_by_product(orders: list, product_hint: str) -> list:
    try:
        products = load_json_dataset("products.json", required=True)
        matching_products = []
        product_hint_lower = product_hint.lower()

        for product in products:
            product_name = (product.get("name") or "").lower()
            product_id = product.get("product_id") or product.get("id")

            if product_hint_lower in product_name or product_name in product_hint_lower:
                matching_products.append(product_id)

        return [o for o in orders if o.get("product_id") in matching_products]
    except Exception:
        return []


def create_dynamic_ticket(
    parsed_input: Dict[str, Any],
    customer: Dict[str, Any],
    order: Optional[Dict[str, Any]] = None,
    inferred: bool = False,
    *,
    order_resolution: Optional[Dict[str, Any]] = None,
    explicit_order_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], bool]:
    """
    Construct a ticket using evidence-based clarification rather than discarding
    explicit validated intents below an arbitrary parser confidence threshold.
    """
    ticket_id = f"dynamic_{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"
    customer_id = customer.get("customer_id") or customer.get("id")
    order_id = order.get("order_id") or order.get("id") if order else None
    product_id = order.get("product_id") if order else None

    confidence = parsed_input.get("confidence", 0.5)
    issue_type = parsed_input.get("issue_type", "inquiry")
    intent = parsed_input.get("intent", "inquiry")
    resolution_status = (
        order_resolution.get("status")
        if isinstance(order_resolution, dict)
        else ("matched" if order else "unspecified")
    )
    missing_info = (
        order_resolution.get("missing_info")
        if isinstance(order_resolution, dict)
        else None
    )
    candidate_ids: List[str] = (
        list(order_resolution.get("candidate_order_ids") or [])
        if isinstance(order_resolution, dict)
        else []
    )
    req_order = explicit_order_id or parsed_input.get("order_id_hint")

    # Targeted evidence-based clarification rules (preserve explicit intents when order/policy is valid)
    if parsed_input.get("is_conflicting"):
        issue_type = "ask_clarification"
        missing_info = "conflicting_intent"
    elif issue_type == "ask_clarification":
        missing_info = missing_info or "issue_details"
    elif order is None and issue_type != "inquiry":
        if resolution_status in ("multiple_orders", "product_mismatch", "unknown_order", "unauthorized_order", "no_orders"):
            missing_info = missing_info or resolution_status

    ticket = {
        "ticket_id": ticket_id,
        "id": ticket_id,
        "customer_id": customer_id,
        "customer_email": customer.get("email"),
        "order_id": order_id,
        "product_id": product_id,
        "issue_type": issue_type,
        "subject": _generate_subject(parsed_input, issue_type),
        "body": parsed_input.get("raw_text"),
        "source": "user_input",
        "created_at": datetime.utcnow().isoformat() + "Z",
        "tier": _map_tier_to_ticket_tier(customer.get("tier")),
        "is_dynamic": True,
        "parsing_confidence": confidence,
        "user_intent": intent,
        "urgency": parsed_input.get("urgency", "normal"),
        "inferred": inferred,
        "order_resolution_status": resolution_status,
        "missing_info": missing_info,
        "candidate_order_ids": candidate_ids,
        "explicit_order_requested": req_order,
        "product_hint": parsed_input.get("product_hint"),
        "is_conflicting": bool(parsed_input.get("is_conflicting")),
        "is_ambiguous": bool(parsed_input.get("is_ambiguous")),
    }

    return ticket, inferred


def _generate_subject(parsed_input: Dict[str, Any], issue_type: str) -> str:
    issue = issue_type or parsed_input.get("issue_type", "inquiry")
    product = parsed_input.get("product_hint")

    if issue == "ask_clarification":
        return "Clarification needed"

    labels = {
        "damaged": "Damaged item",
        "defective": "Defective product",
        "wrong_item": "Wrong item received",
        "cancellation": "Cancellation request",
        "refund_status": "Refund status inquiry",
        "shipping_inquiry": "Shipping inquiry",
        "order_status": "Order status inquiry",
        "change_of_mind": "Return request",
        "refund": "Refund request",
    }
    parts = [labels.get(issue, "Customer inquiry")]

    if product:
        parts.append(f"({product})")

    return " ".join(parts)


def _map_tier_to_ticket_tier(customer_tier: str) -> int:
    tier_map = {
        "vip": 1,
        "premium": 2,
        "standard": 1,
        "basic": 1,
    }
    return tier_map.get((customer_tier or "").lower(), 1)


def validate_user_input(
    email: Optional[str] = None,
    customer_id: Optional[str] = None,
) -> Tuple[bool, str]:
    clean_email = email.strip() if isinstance(email, str) and email.strip() else None
    clean_id = customer_id.strip() if isinstance(customer_id, str) and customer_id.strip() else None

    if not clean_email and not clean_id:
        return False, "ERROR: Please provide either email address or customer ID"

    email_customer = get_customer_by_email(clean_email) if clean_email else None
    if clean_email and not email_customer:
        return False, "ERROR: Customer account not found for the provided email"

    id_customer = get_customer_by_id(clean_id) if clean_id else None
    if clean_id and not id_customer:
        return False, "ERROR: Customer account not found for the provided customer ID"

    if email_customer and id_customer:
        if email_customer.get("customer_id") != id_customer.get("customer_id"):
            return False, "ERROR: Provided email and customer ID do not match the same account"

    return True, ""


def normalize_policy_name(policy: str) -> str:
    """Ensure policy name is safe and standard."""
    allowed_policies = {
        "vip_override_policy",
        "fraud_detection_policy",
        "warranty_escalation_policy",
        "damaged_item_policy",
        "return_policy",
        "inquiry_policy",
        "refund_policy",
        "knowledge_base_inquiry",
        "shipping_status_check",
        "order_status_check",
        "order_validation",
        "order_ownership_validation",
        "product_validation",
        "input_validation",
        "identity_validation",
        "cancellation_policy",
        "clarification_required",
        "standard_policy",
    }

    if not policy or not isinstance(policy, str):
        return "standard_policy"

    if policy in allowed_policies:
        return policy

    policy_lower = policy.lower().strip()

    if "vip" in policy_lower or "override" in policy_lower:
        return "vip_override_policy"
    if "fraud" in policy_lower:
        return "fraud_detection_policy"
    if "warranty" in policy_lower:
        return "warranty_escalation_policy"
    if "damaged" in policy_lower or "damage" in policy_lower:
        return "damaged_item_policy"
    if "order_status" in policy_lower:
        return "order_status_check"
    if "shipping" in policy_lower:
        return "shipping_status_check"
    if "ownership" in policy_lower:
        return "order_ownership_validation"
    if "order_validation" in policy_lower:
        return "order_validation"
    if "product_validation" in policy_lower:
        return "product_validation"
    if "input_validation" in policy_lower:
        return "input_validation"
    if "identity_validation" in policy_lower:
        return "identity_validation"
    if "return" in policy_lower:
        return "return_policy"
    if "inquiry" in policy_lower or "question" in policy_lower:
        return "inquiry_policy"
    if "refund" in policy_lower:
        return "refund_policy"

    return "standard_policy"


def generate_reasoning(
    issue_type: str,
    customer_tier: str,
    order_status: Optional[str],
    decision: str,
    product_name: Optional[str] = None,
) -> str:
    """Generate human-readable reasoning for decision."""

    if decision in ("ask", "ask_clarification"):
        if not product_name:
            return "Need clarification on which order and issue occurred."
        return f"Need more details about the {product_name} issue to make a decision."

    if decision == "reply":
        if issue_type == "inquiry":
            return "Customer inquiry. Providing information from knowledge base."
        if issue_type == "order_status":
            return "Checking order status from customer records."
        if issue_type == "shipping_inquiry":
            return "Checking shipping status and tracking information."
        if issue_type == "refund_status":
            return "Checking verified refund status on the order."
        return "Responding to customer inquiry."

    if decision == "escalate":
        if customer_tier == "vip":
            return f"VIP customer with {issue_type} issue. Escalating for priority handling."
        if issue_type == "damaged":
            return "Item arrived damaged. Escalating for specialist replacement or refund review."
        if issue_type == "fraud":
            return "Fraud indicators detected. Escalating for investigation."
        if issue_type == "defective":
            return "Product defect reported. Escalating for warranty evaluation."
        if issue_type == "wrong_item":
            return "Wrong item received. Escalating for specialist exchange or refund review."
        return "Escalating for manual review."

    if decision == "refund":
        reason = f"Evaluating refund eligibility for {issue_type} "
        if product_name:
            reason += f"{product_name} "
        reason += f"({customer_tier} customer)"
        return reason

    if decision == "exchange":
        product_text = f"{product_name} " if product_name else ""
        return f"Evaluating exchange eligibility for {product_text}due to {issue_type}."

    return "Processing request according to policy."


def get_product(product_id: str) -> Optional[Dict[str, Any]]:
    """Fetch product data by ID without mutating shared data."""
    if not product_id:
        return None
    return _tool_get_product(product_id)
