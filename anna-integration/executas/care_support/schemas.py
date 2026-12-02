"""Input validation and structured response builders for care_support."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from care_support.errors import (
    ERR_INVALID_IDENTITY,
    ERR_VALIDATION,
    CareIdentityError,
    CareValidationError,
)


_ALLOWED_KEYS = {"message", "customer_email", "customer_id", "order_id"}
_EMAIL_RE = re.compile(r"^[^@\s<>()\[\],;:\"]+@[^@\s<>()\[\],;:\"]+\.[^@\s<>()\[\],;:\"]{2,}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MAX_MESSAGE_LENGTH = 10000


@dataclass(frozen=True)
class CareSupportInput:
    """Validated input arguments for the care_support tool."""

    message: str
    customer_email: Optional[str] = None
    customer_id: Optional[str] = None
    order_id: Optional[str] = None


def validate_care_support_input(arguments: Any) -> CareSupportInput:
    """Validate and normalize raw tool arguments without mutating the input."""
    if not isinstance(arguments, dict):
        raise CareValidationError("Tool arguments must be a JSON object.")

    unknown_keys = sorted(set(arguments.keys()) - _ALLOWED_KEYS)
    if unknown_keys:
        raise CareValidationError(
            f"Unsupported argument(s): {', '.join(unknown_keys)}. "
            f"Allowed fields: message, customer_email, customer_id, order_id."
        )

    raw_message = arguments.get("message")
    if not isinstance(raw_message, str):
        raise CareValidationError("Field 'message' is required and must be a string.")

    message = raw_message.strip()
    if not message:
        raise CareValidationError("Field 'message' cannot be empty.")
    if len(message) > _MAX_MESSAGE_LENGTH:
        raise CareValidationError(
            f"Field 'message' exceeds maximum allowed length of {_MAX_MESSAGE_LENGTH} characters."
        )

    raw_email = arguments.get("customer_email")
    customer_email: Optional[str] = None
    if raw_email is not None:
        if not isinstance(raw_email, str):
            raise CareValidationError("Field 'customer_email' must be a string.")
        stripped_email = raw_email.strip()
        if stripped_email:
            if len(stripped_email) > 254 or not _EMAIL_RE.match(stripped_email):
                raise CareIdentityError(
                    ERR_INVALID_IDENTITY,
                    "Invalid 'customer_email' format.",
                    status="invalid_identity",
                )
            customer_email = stripped_email.lower()

    raw_customer_id = arguments.get("customer_id")
    customer_id: Optional[str] = None
    if raw_customer_id is not None:
        if not isinstance(raw_customer_id, str):
            raise CareValidationError("Field 'customer_id' must be a string.")
        stripped_id = raw_customer_id.strip()
        if stripped_id:
            if not _ID_RE.match(stripped_id):
                raise CareIdentityError(
                    ERR_INVALID_IDENTITY,
                    "Invalid 'customer_id' format.",
                    status="invalid_identity",
                )
            customer_id = stripped_id

    raw_order_id = arguments.get("order_id")
    order_id: Optional[str] = None
    if raw_order_id is not None:
        if not isinstance(raw_order_id, str):
            raise CareValidationError("Field 'order_id' must be a string.")
        stripped_order = raw_order_id.strip()
        if stripped_order:
            if not _ID_RE.match(stripped_order):
                raise CareValidationError("Invalid 'order_id' format.")
            order_id = stripped_order.upper()

    return CareSupportInput(
        message=message,
        customer_email=customer_email,
        customer_id=customer_id,
        order_id=order_id,
    )


def sanitize_actions(raw_actions: Any) -> List[Dict[str, Any]]:
    """Strip unnecessary PII (such as email) from CARE action entries."""
    if not isinstance(raw_actions, list):
        return []

    sanitized: List[Dict[str, Any]] = []
    for entry in raw_actions:
        if not isinstance(entry, dict):
            continue
        res = entry.get("result")
        if not isinstance(res, dict):
            sanitized.append({"action": entry.get("action"), "action_status": "unknown", "simulated": True})
            continue

        item: Dict[str, Any] = {
            "action": res.get("action") or entry.get("action"),
            "success": bool(res.get("success", False)),
            "action_status": res.get("action_status") or res.get("status") or "simulated",
            "simulated": bool(res.get("simulated", True)),
        }
        for safe_key in ("order_id", "amount", "priority", "recommended_queue", "requires_review", "note", "reason"):
            if safe_key in res and res[safe_key] is not None:
                item[safe_key] = res[safe_key]
        sanitized.append(item)

    return sanitized


def sanitize_fraud_details(raw_fraud: Any) -> Optional[Dict[str, Any]]:
    """Return safe, PII-free fraud evaluation summary."""
    if not isinstance(raw_fraud, dict):
        return None
    return {
        "claimed_tier": raw_fraud.get("claimed_tier"),
        "actual_tier": raw_fraud.get("actual_tier"),
        "fraud_score": raw_fraud.get("fraud_score"),
        "fraud_indicators": list(raw_fraud.get("fraud_indicators") or []),
    }


def build_success_envelope(data: Dict[str, Any], duration_ms: Optional[int] = None) -> Dict[str, Any]:
    """Build official Anna InvokeResult success envelope."""
    envelope: Dict[str, Any] = {
        "success": True,
        "data": data,
        "error": None,
    }
    if duration_ms is not None:
        envelope["duration_ms"] = duration_ms
    return envelope


def build_error_envelope(
    code: str,
    message: str,
    *,
    status: str = "error",
    requires_escalation: bool = False,
    duration_ms: Optional[int] = None,
) -> Dict[str, Any]:
    """Build official Anna InvokeResult recoverable failure envelope."""
    envelope: Dict[str, Any] = {
        "success": False,
        "data": {
            "error_code": code,
            "status": status,
            "requires_escalation": requires_escalation,
        },
        "error": f"[{code}] {message}",
    }
    if duration_ms is not None:
        envelope["duration_ms"] = duration_ms
    return envelope
