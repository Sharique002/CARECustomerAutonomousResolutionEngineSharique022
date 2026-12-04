"""Adapter connecting Anna's Python Executa protocol to CARE's real services."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

from care_support.errors import (
    ERR_ACTION_FAILED,
    ERR_CARE_UNAVAILABLE,
    ERR_INTERNAL,
    ERR_INVALID_IDENTITY,
    ERR_ORDER_NOT_FOUND,
    ERR_UNKNOWN_CUSTOMER,
    CareExecutaError,
)
from care_support.schemas import (
    CareSupportInput,
    build_error_envelope,
    build_success_envelope,
    sanitize_actions,
    sanitize_fraud_details,
    validate_care_support_input,
)


_REQUIRED_DATA_FILES = (
    "customers.json",
    "orders.json",
    "products.json",
    "knowledge-base.md",
)


def _has_engine_modules(candidate: Path) -> bool:
    return (
        (candidate / "decision_engine.py").is_file()
        and (candidate / "agent" / "brain.py").is_file()
    )


def _is_care_root(candidate: Path) -> bool:
    return (
        _has_engine_modules(candidate)
        and (candidate / "data" / "customers.json").is_file()
    )


def _is_packaged_install() -> bool:
    parts = {part.lower() for part in Path(__file__).resolve().parts}
    return "site-packages" in parts or "dist-packages" in parts


def resolve_care_root(override: Optional[Path] = None) -> Optional[Path]:
    """Locate the CARE repository root cleanly without hardcoding user drives."""
    if override is not None:
        cand = Path(override)
        return cand if _is_care_root(cand) else None

    env_root = os.environ.get("CARE_PROJECT_ROOT", "").strip()
    if env_root:
        cand = Path(env_root)
        return cand if _is_care_root(cand) else None

    candidates = []
    cwd = Path.cwd().resolve()
    candidates.extend([cwd, *cwd.parents])

    if not _is_packaged_install():
        here = Path(__file__).resolve()
        candidates.extend([here.parent, *here.parents])

    seen = set()
    for cand in candidates:
        resolved = str(cand)
        if resolved in seen:
            continue
        seen.add(resolved)
        if _is_care_root(cand):
            return cand

    return None


def _ensure_care_on_path(care_root: Optional[Path]) -> None:
    if care_root is None:
        return
    root_str = str(care_root)
    if _has_engine_modules(care_root) and root_str not in sys.path:
        sys.path.insert(0, root_str)


def check_readiness(care_root_override: Optional[Path] = None) -> Dict[str, Any]:
    """
    Verify CARE integration readiness separately from process liveness.

    Supports both local source checkouts and standalone packaged wheel deployments
    (`care-engine` package + explicit `CARE_DATA_DIR` / `CARE_PROJECT_ROOT`).
    Returns sanitized status without exposing credentials, environment variables,
    or customer data.
    """
    packaged = _is_packaged_install()
    care_root = resolve_care_root(care_root_override)

    checks: Dict[str, Any] = {
        "process": "alive",
        "care_root_found": care_root is not None,
        "package_mode": "installed_package" if (packaged and care_root is None) else "local_repository",
        "imports_ok": False,
        "data_dir_configured": False,
        "data_files_ok": False,
    }

    if care_root_override is not None and care_root is None:
        return {
            "ready": False,
            "status": "error",
            "message": "CARE repository root could not be located.",
            "details": checks,
        }

    _ensure_care_on_path(care_root)

    try:
        import decision_engine  # noqa: F401
        import agent.brain  # noqa: F401
        import utils.input_parser  # noqa: F401
        import utils.dynamic_helpers  # noqa: F401
        import utils.confidence_calculator  # noqa: F401
        import utils.result_formatter  # noqa: F401
        import utils.logger  # noqa: F401
        from utils.runtime_paths import resolve_data_dir_with_source

        checks["imports_ok"] = True
    except ModuleNotFoundError as exc:
        return {
            "ready": False,
            "status": "error",
            "message": (
                f"Missing required CARE core dependency ({exc.name or 'care-engine'}). "
                "Install 'care-engine' alongside 'tool-dev-care-support' or set CARE_PROJECT_ROOT."
            ),
            "details": checks,
        }
    except Exception as exc:
        return {
            "ready": False,
            "status": "error",
            "message": f"Failed to import CARE modules: {type(exc).__name__}",
            "details": checks,
        }

    override_for_data = care_root_override if care_root_override is not None else care_root
    data_dir, data_source = resolve_data_dir_with_source(override=override_for_data)
    checks["data_dir_configured"] = data_dir is not None
    if data_source:
        checks["data_source"] = data_source
    if data_dir is not None and care_root is None:
        checks["care_root_found"] = True

    if data_dir is None:
        return {
            "ready": False,
            "status": "error",
            "message": (
                "CARE engine modules loaded, but CARE dataset directory is not configured. "
                "Set CARE_DATA_DIR (or CARE_PROJECT_ROOT) to a directory containing "
                "customers.json, orders.json, products.json, and knowledge-base.md."
            ),
            "details": checks,
        }

    file_checks: Dict[str, bool] = {}
    all_files_ok = True
    for filename in _REQUIRED_DATA_FILES:
        path = data_dir / filename
        ok = False
        if path.is_file():
            try:
                if filename.endswith(".json"):
                    with open(path, "r", encoding="utf-8") as handle:
                        parsed = json.load(handle)
                    ok = isinstance(parsed, list)
                else:
                    with open(path, "r", encoding="utf-8") as handle:
                        ok = bool(handle.read(16))
            except Exception:
                ok = False
        file_checks[filename] = ok
        if not ok:
            all_files_ok = False

    checks["data_files_ok"] = all_files_ok
    checks["data_files"] = file_checks

    if not all_files_ok:
        missing = [k for k, v in file_checks.items() if not v]
        return {
            "ready": False,
            "status": "error",
            "message": f"Required CARE data file(s) unavailable or invalid: {', '.join(missing)}",
            "details": checks,
        }

    return {
        "ready": True,
        "status": "ready",
        "message": "CARE engine and datasets verified.",
        "details": checks,
    }


def _apply_care_safety_rules(result: Dict[str, Any], inferred: bool, normalize_policy_name, generate_reasoning, ConfidenceCalculator) -> Dict[str, Any]:
    if result.get("error"):
        return result

    if not result.get("decision"):
        result["decision"] = "ask_clarification"
    if not result.get("confidence") or result.get("confidence") == 0:
        result["confidence"] = 0.5

    result["confidence"] = ConfidenceCalculator.validate_confidence(result.get("confidence"))

    if not result.get("policy_applied") or result.get("policy_applied") == "Unknown":
        result["policy_applied"] = normalize_policy_name(result.get("policy_applied", "standard_policy"))
    else:
        result["policy_applied"] = normalize_policy_name(result.get("policy_applied"))

    if not result.get("reason"):
        result["reason"] = generate_reasoning(
            issue_type=result.get("issue_type", "inquiry"),
            customer_tier=result.get("customer_tier", "standard"),
            order_status=result.get("order_status"),
            decision=result.get("decision"),
        )

    if result.get("decision") == "escalate" and not result.get("escalated"):
        result["escalated"] = True

    result["inferred"] = inferred
    return result


def _build_customer_message(formatted: Dict[str, Any]) -> str:
    """Construct a truthful customer-facing summary from CARE's formatted output."""
    decision = (formatted.get("decision_type") or "").lower()
    reason = (formatted.get("reason") or "").strip()
    actions = formatted.get("actions") or []

    if decision == "reply" and actions:
        res = actions[-1].get("result") if isinstance(actions[-1], dict) else None
        if isinstance(res, dict) and res.get("message"):
            return str(res["message"])

    if reason:
        return reason

    explanation = (formatted.get("explanation") or "").strip()
    if explanation:
        return explanation

    return "Your support request has been evaluated by CARE."


def _derive_overall_status(formatted: Dict[str, Any]) -> str:
    decision = (formatted.get("decision_type") or "").lower()
    if formatted.get("status") == "failed":
        return "failed"
    if decision in ("ask", "ask_clarification"):
        return "clarification_required"
    if decision == "escalate" or formatted.get("requires_escalation"):
        return "escalation_required"
    if decision == "reject":
        return "rejected"
    return "completed"


def process_care_support(
    arguments: Any,
    context: Optional[Dict[str, Any]] = None,
    *,
    care_root_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Validate arguments, verify CARE readiness, execute CARE's real support pipeline,
    and return an official Anna InvokeResult dictionary.
    """
    start = time.monotonic()

    def _elapsed_ms() -> int:
        return max(0, int((time.monotonic() - start) * 1000))

    try:
        validated: CareSupportInput = validate_care_support_input(arguments)
    except CareExecutaError as exc:
        return build_error_envelope(
            exc.code,
            exc.message,
            status=exc.status,
            requires_escalation=exc.requires_escalation,
            duration_ms=_elapsed_ms(),
        )

    readiness = check_readiness(care_root_override)
    if not readiness.get("ready"):
        return build_error_envelope(
            ERR_CARE_UNAVAILABLE,
            readiness.get("message", "CARE engine is unavailable."),
            status="unavailable",
            requires_escalation=True,
            duration_ms=_elapsed_ms(),
        )

    care_root = resolve_care_root(care_root_override)
    _ensure_care_on_path(care_root)

    try:
        from agent.brain import AgentBrain
        from utils.confidence_calculator import ConfidenceCalculator
        from utils.dynamic_helpers import (
            create_dynamic_ticket,
            generate_reasoning,
            get_customer_by_email,
            get_customer_by_id,
            get_product,
            normalize_policy_name,
            resolve_order_for_customer,
            validate_user_input,
        )
        from utils.input_parser import parse_user_input
        from utils.logger import Logger
        from utils.result_formatter import ResultFormatter
    except Exception as exc:
        return build_error_envelope(
            ERR_CARE_UNAVAILABLE,
            f"Unable to load CARE services: {type(exc).__name__}",
            status="unavailable",
            requires_escalation=True,
            duration_ms=_elapsed_ms(),
        )

    # Ensure CARE's diagnostic prints never hit JSON-RPC stdout
    logger = Logger(stream=sys.stderr)
    invoke_id = context.get("invoke_id") if isinstance(context, dict) else None
    if invoke_id:
        logger.log("ANNA", "Processing care_support request", {"invoke_id": str(invoke_id)})

    try:
        parsed = parse_user_input(validated.message)

        # Missing identity: ask safely without substituting any demo customer
        if not validated.customer_email and not validated.customer_id:
            return build_success_envelope(
                {
                    "ticket_id": None,
                    "decision": "ask_clarification",
                    "confidence": 0.35,
                    "confidence_reason": "Low confidence: customer identification is required before verifying account or order records.",
                    "confidence_breakdown": {
                        "data_completeness": 0.0,
                        "policy_clarity": 0.0,
                        "risk_penalty": 0.0,
                        "inference_penalty": 0.0,
                    },
                    "policy_applied": "identity_validation",
                    "requires_escalation": False,
                    "reason": "Customer identification (customer_email or customer_id) is required to verify your account and look up your order.",
                    "customer_message": "To verify your account and check order eligibility, please provide your registered email address or customer ID.",
                    "reasoning_steps": [
                        f"Issue type detected: {parsed.get('issue_type', 'inquiry')}",
                        "No customer_email or customer_id provided; refusing to guess or substitute a default account",
                    ],
                    "inferred": False,
                    "actions": [],
                    "action_status": "pending",
                    "simulated": True,
                    "status": "clarification_required",
                    "fraud_details": None,
                    "order_context": None,
                },
                duration_ms=_elapsed_ms(),
            )

        # Verify customer identity cleanly (reject unknown or conflicting identities)
        is_valid, err_msg = validate_user_input(validated.customer_email, validated.customer_id)
        if not is_valid:
            if "do not match the same account" in err_msg:
                return build_error_envelope(
                    ERR_INVALID_IDENTITY,
                    "Provided customer_email and customer_id do not match the same account.",
                    status="identity_conflict",
                    requires_escalation=False,
                    duration_ms=_elapsed_ms(),
                )
            return build_error_envelope(
                ERR_UNKNOWN_CUSTOMER,
                "No matching customer account was found for the provided identity.",
                status="unknown_customer",
                requires_escalation=False,
                duration_ms=_elapsed_ms(),
            )

        customer = (
            get_customer_by_email(validated.customer_email)
            if validated.customer_email
            else get_customer_by_id(validated.customer_id)
        )
        if not customer:
            return build_error_envelope(
                ERR_UNKNOWN_CUSTOMER,
                "No matching customer account was found for the provided identity.",
                status="unknown_customer",
                requires_escalation=False,
                duration_ms=_elapsed_ms(),
            )

        customer_id = customer.get("customer_id") or customer.get("id")
        product_hint = parsed.get("product_hint")
        msg_order_id = parsed.get("order_id_hint")
        if validated.order_id and msg_order_id and validated.order_id.upper() != msg_order_id.upper():
            return build_error_envelope(
                ERR_ORDER_NOT_FOUND,
                f"Specified order_id ({validated.order_id}) conflicts with order ID mentioned in message ({msg_order_id}).",
                status="order_conflict",
                requires_escalation=False,
                duration_ms=_elapsed_ms(),
            )

        explicit_order_id = validated.order_id or msg_order_id

        order_resolution = resolve_order_for_customer(
            customer_id,
            product_hint=product_hint,
            allow_inference=True,
            explicit_order_id=explicit_order_id,
        )
        order = order_resolution["order"]
        inferred = bool(order_resolution["inferred"])

        # Explicit order requested by caller/text was not found or belongs to a different customer
        if order_resolution["status"] in ("unknown_order", "unauthorized_order") or (
            explicit_order_id and not order
        ):
            return build_error_envelope(
                ERR_ORDER_NOT_FOUND,
                "The specified order ID was not found for this customer account.",
                status="order_not_found",
                requires_escalation=False,
                duration_ms=_elapsed_ms(),
            )

        if not order:
            inferred = False

        product = None
        product_missing = False
        if order:
            pid = order.get("product_id")
            if pid:
                product = get_product(pid)
                if not product:
                    product_missing = True
            else:
                product_missing = True

        # Safe handling when an order exists but product catalog data is missing
        if (
            order
            and product_missing
            and parsed.get("issue_type") not in ("order_status", "shipping_inquiry", "refund_status")
        ):
            ticket, inferred = create_dynamic_ticket(
                parsed,
                customer,
                order,
                inferred,
                order_resolution=order_resolution,
                explicit_order_id=explicit_order_id,
            )
            return build_success_envelope(
                {
                    "ticket_id": ticket.get("ticket_id"),
                    "decision": "ask_clarification",
                    "confidence": 0.55,
                    "confidence_reason": "Product record could not be verified in the catalog.",
                    "confidence_breakdown": {
                        "data_completeness": 0.5,
                        "policy_clarity": 0.1,
                        "risk_penalty": 0.0,
                        "inference_penalty": -0.05 if inferred else 0.0,
                    },
                    "policy_applied": "product_validation",
                    "requires_escalation": True,
                    "reason": "Product details for this order could not be verified in the product catalog. Requesting clarification and flagging for manual review.",
                    "customer_message": "We found your order, but product policy details are unavailable. Please confirm the product details or allow a specialist to review your case.",
                    "reasoning_steps": [
                        f"Order verified: {order.get('order_id')}",
                        "Product record missing or unavailable in catalog",
                        "Requesting clarification and recommending specialist review",
                    ],
                    "inferred": inferred,
                    "actions": [],
                    "action_status": "pending",
                    "simulated": True,
                    "status": "clarification_required",
                    "fraud_details": None,
                    "order_context": {
                        "order_id": order.get("order_id"),
                        "status": order.get("status"),
                        "product_id": order.get("product_id"),
                        "inferred": inferred,
                    },
                },
                duration_ms=_elapsed_ms(),
            )

        ticket, inferred = create_dynamic_ticket(
            parsed,
            customer,
            order,
            inferred,
            order_resolution=order_resolution,
            explicit_order_id=explicit_order_id,
        )

        brain = AgentBrain(logger)
        raw_result = asyncio.run(brain.process_ticket(ticket))

        # Never report a failed brain/action execution as successful
        if raw_result.get("status") == "failed":
            return build_error_envelope(
                ERR_ACTION_FAILED,
                raw_result.get("error") or raw_result.get("reason") or "CARE ticket processing failed.",
                status="failed",
                requires_escalation=True,
                duration_ms=_elapsed_ms(),
            )

        safe_result = _apply_care_safety_rules(
            raw_result,
            inferred,
            normalize_policy_name,
            generate_reasoning,
            ConfidenceCalculator,
        )
        formatted = ResultFormatter.format_result(
            safe_result,
            parsed,
            customer,
            order,
            product,
            inferred,
            demo_mode=False,
        )

        if formatted.get("action_status") == "failed" or formatted.get("status") == "failed":
            return build_error_envelope(
                ERR_ACTION_FAILED,
                formatted.get("error") or formatted.get("reason") or "CARE action execution failed.",
                status="failed",
                requires_escalation=True,
                duration_ms=_elapsed_ms(),
            )

        sanitized_actions = sanitize_actions(formatted.get("actions"))
        data: Dict[str, Any] = {
            "ticket_id": formatted.get("ticket_id") or ticket.get("ticket_id"),
            "decision": formatted.get("decision_type"),
            "confidence": formatted.get("confidence"),
            "confidence_reason": formatted.get("confidence_reason"),
            "confidence_breakdown": formatted.get("confidence_breakdown"),
            "policy_applied": formatted.get("policy_applied"),
            "requires_escalation": bool(formatted.get("requires_escalation", False)),
            "reason": formatted.get("reason"),
            "customer_message": _build_customer_message(formatted),
            "reasoning_steps": list(formatted.get("reasoning_steps") or []),
            "inferred": bool(formatted.get("inferred", False)),
            "actions": sanitized_actions,
            "action_status": formatted.get("action_status") or "simulated",
            "simulated": True,
            "status": _derive_overall_status(formatted),
            "fraud_details": sanitize_fraud_details(formatted.get("fraud_details")),
            "order_context": (
                {
                    "order_id": order.get("order_id"),
                    "status": order.get("status"),
                    "product_id": order.get("product_id"),
                    "inferred": inferred,
                }
                if order
                else None
            ),
        }

        if invoke_id:
            data["correlation_id"] = str(invoke_id)

        return build_success_envelope(data, duration_ms=_elapsed_ms())

    except CareExecutaError as exc:
        return build_error_envelope(
            exc.code,
            exc.message,
            status=exc.status,
            requires_escalation=exc.requires_escalation,
            duration_ms=_elapsed_ms(),
        )
    except Exception as exc:
        logger.log_error(
            ticket_id=str(invoke_id or "anna"),
            component="care_support_adapter",
            error_message=f"{type(exc).__name__}: {exc}",
            error_type="internal_error",
        )
        return build_error_envelope(
            ERR_INTERNAL,
            "An internal error occurred while processing the support request.",
            status="error",
            requires_escalation=True,
            duration_ms=_elapsed_ms(),
        )
