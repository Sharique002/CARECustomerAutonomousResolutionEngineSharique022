# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Actions Executor
# Description: Evaluates and records decisions with truthful statuses
# =========================================================

from typing import Any, Dict, Optional


def execute_action(
    action_type: str,
    ticket: Optional[Dict[str, Any]],
    customer: Optional[Dict[str, Any]],
    order: Optional[Dict[str, Any]],
    decision: Any,
) -> Dict[str, Any]:
    """
    Evaluate and record the action for a decision type.

    All actions in CARE are currently local policy evaluations without
    external payment, order-management, email, or ticketing integrations,
    so they explicitly report truthful statuses (`simulated`, `recommended`,
    `drafted`, `pending`, or `failed`).
    """
    safe_ticket = ticket if isinstance(ticket, dict) else {}
    safe_customer = customer if isinstance(customer, dict) else {}
    safe_order = order if isinstance(order, dict) else {}
    normalized = (action_type or "").strip().lower()

    if normalized == "refund":
        return _execute_refund(safe_ticket, safe_customer, safe_order, decision)
    if normalized == "cancel":
        return _execute_cancel(safe_ticket, safe_customer, safe_order, decision)
    if normalized == "escalate":
        return _execute_escalate(safe_ticket, safe_customer, safe_order, decision)
    if normalized == "reply":
        return _execute_reply(safe_ticket, safe_customer, safe_order, decision)
    if normalized in ("ask", "ask_clarification"):
        return _execute_ask(normalized, safe_ticket, safe_customer, safe_order, decision)
    if normalized == "reject":
        return _execute_reject(safe_ticket, safe_customer, safe_order, decision)

    return {
        "success": False,
        "status": "failed",
        "action": action_type,
        "action_status": "failed",
        "simulated": True,
        "reason": f"Unknown action type: {action_type}",
    }


def _extract_reason(decision: Any, default: str) -> str:
    return getattr(decision, "reason", None) or getattr(decision, "rationale", None) or default


def _extract_confidence(decision: Any) -> float:
    val = getattr(decision, "confidence", 0.0)
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def _resolve_ids(ticket: Dict[str, Any], order: Dict[str, Any]) -> tuple[Optional[str], Optional[str]]:
    ticket_id = ticket.get("ticket_id") or ticket.get("id")
    order_id = order.get("order_id") or order.get("id")
    return ticket_id, order_id


def _execute_refund(
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    if not order_id:
        return {
            "success": False,
            "status": "failed",
            "action": "refund",
            "action_status": "failed",
            "simulated": True,
            "ticket_id": ticket_id,
            "reason": "Cannot evaluate refund without a verified order ID.",
        }

    refund_amount = round(float(order.get("amount") or 0.0), 2)
    reason = _extract_reason(decision, "Refund approved per policy")

    return {
        "success": True,
        "status": "simulated",
        "action": "refund",
        "action_status": "simulated",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "amount": refund_amount,
        "reason": reason,
        "confidence": _extract_confidence(decision),
        "note": "Simulated refund evaluation only; no external payment gateway was called.",
    }


def _execute_cancel(
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    if not order_id:
        return {
            "success": False,
            "status": "failed",
            "action": "cancel",
            "action_status": "failed",
            "simulated": True,
            "ticket_id": ticket_id,
            "reason": "Cannot evaluate cancellation without a verified order ID.",
        }

    reason = _extract_reason(decision, "Order cancellation eligible per policy")

    return {
        "success": True,
        "status": "simulated",
        "action": "cancel",
        "action_status": "simulated",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "reship_initiated": False,
        "reason": reason,
        "confidence": _extract_confidence(decision),
        "note": "Simulated cancellation evaluation only; no order management API was called.",
    }


def _execute_escalate(
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    reason = _extract_reason(decision, "Requires human specialist review")
    tier = (customer.get("tier") or "standard").lower()
    priority = "high" if customer.get("priority") == "high" or tier == "vip" else "normal"

    return {
        "success": True,
        "status": "recommended",
        "action": "escalate",
        "action_status": "recommended",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "assigned_to": None,
        "recommended_queue": "human_agent",
        "priority": priority,
        "reason": reason,
        "requires_review": True,
        "note": "Human escalation recommended; no external ticketing system was contacted.",
    }


def _execute_reply(
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    reason = _extract_reason(decision, "")
    issue_type = ticket.get("issue_type") or "inquiry"
    drafted_message = reason or f"Thank you for contacting us regarding your {issue_type} request."

    compensation = "none"
    if hasattr(decision, "estimated_impact") and isinstance(decision.estimated_impact, dict):
        compensation = decision.estimated_impact.get("compensation", "none")

    return {
        "success": True,
        "status": "drafted",
        "action": "reply",
        "action_status": "drafted",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "message": drafted_message,
        "compensation": compensation,
        "reason": reason,
        "note": "Customer reply drafted only; no external notification service was called.",
    }


def _execute_ask(
    action_type: str,
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    reason = _extract_reason(decision, "Additional details required from customer.")

    return {
        "success": True,
        "status": "pending",
        "action": action_type,
        "action_status": "pending",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "clarification_required": True,
        "message": reason,
        "reason": reason,
        "note": "Clarification prompt generated; awaiting customer response.",
    }


def _execute_reject(
    ticket: Dict[str, Any],
    customer: Dict[str, Any],
    order: Dict[str, Any],
    decision: Any,
) -> Dict[str, Any]:
    ticket_id, order_id = _resolve_ids(ticket, order)
    reason = _extract_reason(decision, "Request does not satisfy return policy criteria.")

    return {
        "success": True,
        "status": "simulated",
        "action": "reject",
        "action_status": "simulated",
        "simulated": True,
        "ticket_id": ticket_id,
        "order_id": order_id,
        "reason": reason,
        "confidence": _extract_confidence(decision),
        "note": "Policy denial evaluated; no external customer notification was sent.",
    }
