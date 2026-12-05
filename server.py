"""
CARE — Customer Autonomous Resolution Engine
Web API Server (FastAPI)
Serves the CARE agent as a REST API for the Next.js frontend.
"""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Any, Dict, Optional

from agent.brain import AgentBrain
from utils.logger import Logger
from utils.input_parser import parse_user_input
from utils.dynamic_helpers import (
    get_customer_by_email,
    get_customer_by_id,
    resolve_order_for_customer,
    create_dynamic_ticket,
    generate_reasoning,
    get_product,
    normalize_policy_name,
)
from utils.confidence_calculator import ConfidenceCalculator
from utils.decision_explainer import DecisionExplainer
from utils.result_formatter import ResultFormatter

# ─── App ─────────────────────────────────────────────────────

app = FastAPI(
    title="CARE API",
    description="Customer Autonomous Resolution Engine — REST API",
    version="1.0.0",
)

# ─── CORS (restricted to configured frontend/dev origins) ──────

_DEFAULT_CORS_ORIGINS = [
    "https://care-frontend-five.vercel.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5180",
    "http://127.0.0.1:5180",
]
_env_origins = os.environ.get("CARE_CORS_ORIGINS", "").strip()
_parsed_origins = (
    [o.strip().rstrip("/") for o in _env_origins.split(",") if o.strip() and o.strip() != "*"]
    if _env_origins
    else _DEFAULT_CORS_ORIGINS
)
_ALLOWED_ORIGINS = _parsed_origins or _DEFAULT_CORS_ORIGINS
_DEFAULT_CORS_ORIGIN_REGEX = (
    r"^https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*(?:anna\.ai|anna\.partners)$"
)


def _resolve_cors_origin_regex(raw_regex: str) -> str:
    """Validate optional CARE_CORS_ORIGIN_REGEX while blocking catch-all wildcards."""
    candidate = raw_regex.strip()
    if not candidate or "*" == candidate or ".*" in candidate or ".+" in candidate:
        return _DEFAULT_CORS_ORIGIN_REGEX
    try:
        compiled = re.compile(candidate)
    except re.error:
        return _DEFAULT_CORS_ORIGIN_REGEX
    for untrusted in ("https://evil.example.com", "http://evil.example.com", "null", ""):
        if compiled.match(untrusted):
            return _DEFAULT_CORS_ORIGIN_REGEX
    return candidate


_CORS_ORIGIN_REGEX = _resolve_cors_origin_regex(
    os.environ.get("CARE_CORS_ORIGIN_REGEX", "")
)
_ORDER_ID_PATTERN = re.compile(r"^ORD-\d{3,10}$", re.IGNORECASE)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_origin_regex=_CORS_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# ─── Request / Response Models ───────────────────────────────


class ProcessRequest(BaseModel):
    input: str = Field(..., description="Natural language customer message")
    email: Optional[str] = Field(None, description="Customer email address")
    customer_id: Optional[str] = Field(None, description="Customer ID (alternative to email)")
    order_id: Optional[str] = Field(None, description="Optional explicit order ID (e.g., ORD-1008)")


class ConfidenceBreakdown(BaseModel):
    data_completeness: Optional[float] = None
    policy_clarity: Optional[float] = None
    risk_penalty: Optional[float] = None
    inference_penalty: Optional[float] = None


class FraudDetails(BaseModel):
    claimed_tier: Optional[str] = None
    actual_tier: Optional[str] = None
    fraud_score: Optional[float] = None
    fraud_indicators: Optional[list] = None


class ProcessResponse(BaseModel):
    ticket_id: Optional[str] = None
    decision_type: Optional[str] = None
    confidence: Optional[float] = None
    confidence_reason: Optional[str] = None
    confidence_breakdown: Optional[ConfidenceBreakdown] = None
    policy_applied: Optional[str] = None
    reason: Optional[str] = None
    reasoning_steps: Optional[list] = None
    inferred: Optional[bool] = None
    inference_used: Optional[bool] = None
    explanation: Optional[str] = None
    alternatives: Optional[str] = None
    requires_escalation: Optional[bool] = None
    fraud_details: Optional[FraudDetails] = None
    actions: Optional[list] = None
    action_status: Optional[str] = None
    result_state: Optional[str] = None
    simulated: Optional[bool] = None
    processing_time_ms: Optional[float] = None
    order_context: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    status: Optional[str] = None


# ─── Helper: enforce safety rules (from main.py) ────────────


def _enforce_safety_rules(result: dict, inferred: bool = False) -> dict:
    if result.get("error"):
        return result

    if not result.get("decision"):
        result["decision"] = "ask_clarification"
    if not result.get("confidence") or result.get("confidence") == 0:
        result["confidence"] = 0.5

    result["confidence"] = ConfidenceCalculator.validate_confidence(result.get("confidence"))

    if not result.get("policy_applied") or result.get("policy_applied") == "Unknown":
        result["policy_applied"] = normalize_policy_name(
            result.get("policy_applied", "standard_policy")
        )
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


# ─── Routes ──────────────────────────────────────────────────


@app.get("/")
async def root():
    return {
        "service": "CARE API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    """Health check endpoint for Render."""
    return {"status": "healthy"}


def _resolve_verified_customer(
    clean_email: Optional[str],
    clean_customer_id: Optional[str],
):
    """Resolve and verify customer identity without substituting any fallback account."""
    if not clean_email and not clean_customer_id:
        return None, ProcessResponse(
            decision_type="ask",
            confidence=0.35,
            confidence_reason="Low confidence: customer identity is missing.",
            policy_applied="identity_validation",
            reason="Customer identification is required. Please provide a registered email address or customer ID.",
            explanation="To verify your account and check order eligibility, please enter your registered email address or customer ID.",
            requires_escalation=False,
            action_status="pending",
            result_state="needs_info",
            simulated=True,
            status="needs_info",
        )

    email_customer = get_customer_by_email(clean_email) if clean_email else None
    id_customer = get_customer_by_id(clean_customer_id) if clean_customer_id else None

    if email_customer and id_customer:
        if email_customer.get("customer_id") != id_customer.get("customer_id"):
            return None, JSONResponse(
                status_code=400,
                content={
                    "detail": "Provided email and customer_id do not match the same account.",
                    "decision_type": "ask",
                    "confidence": 0.35,
                    "confidence_reason": "Low confidence: provided email and customer ID conflict.",
                    "policy_applied": "identity_validation",
                    "reason": "Provided email and customer ID belong to different customer accounts.",
                    "requires_escalation": False,
                    "action_status": "pending",
                    "result_state": "error",
                    "simulated": True,
                    "error": "Provided email and customer ID do not match the same account",
                    "status": "identity_mismatch",
                },
            )

    if (clean_email and not email_customer) or (clean_customer_id and not id_customer):
        return None, ProcessResponse(
            decision_type="ask",
            confidence=0.35,
            confidence_reason="Low confidence: customer account could not be verified.",
            policy_applied="identity_validation",
            reason="Customer account could not be verified. Please provide a valid registered email or customer ID.",
            explanation="No matching customer account was found for the provided identification.",
            requires_escalation=False,
            action_status="pending",
            result_state="needs_info",
            simulated=True,
            error="Customer account not found",
            status="customer_not_found",
        )

    return (email_customer or id_customer), None


@app.post("/process", response_model=ProcessResponse)
async def process_ticket(request: ProcessRequest):
    """
    Process a customer support request through the CARE agent pipeline.

    Accepts natural language input and optionally an email, customer ID, and order ID.
    Returns the agent's decision, confidence, policy, and reasoning.
    """
    logger = Logger()

    try:
        user_text = request.input.strip()
        if not user_text:
            raise HTTPException(status_code=400, detail="Input text is required")
        if len(user_text) > 4000:
            raise HTTPException(status_code=400, detail="Input text exceeds maximum length (4000 characters)")

        clean_email = request.email.strip() if isinstance(request.email, str) and request.email.strip() else None
        clean_customer_id = (
            request.customer_id.strip() if isinstance(request.customer_id, str) and request.customer_id.strip() else None
        )
        clean_order_id = request.order_id.strip() if isinstance(request.order_id, str) and request.order_id.strip() else None

        normalized_req_order_id = None
        if clean_order_id:
            if not _ORDER_ID_PATTERN.match(clean_order_id):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid order_id format. Expected format such as ORD-1008.",
                )
            normalized_req_order_id = clean_order_id.upper()

        # Parse user input
        parsed = parse_user_input(user_text)
        logger.log("INPUT", "User input parsed (API)", {
            "issue_type": parsed.get("issue_type"),
            "intent": parsed.get("intent"),
        })

        text_order_id = parsed.get("order_id_hint")
        if normalized_req_order_id and text_order_id and normalized_req_order_id != text_order_id.upper():
            return JSONResponse(
                status_code=400,
                content={
                    "detail": (
                        f"Explicit order_id ({normalized_req_order_id}) conflicts with the order ID "
                        f"mentioned in your message ({text_order_id})."
                    ),
                    "decision_type": "ask_clarification",
                    "confidence": 0.5,
                    "policy_applied": "order_validation",
                    "reason": (
                        f"Explicit order_id ({normalized_req_order_id}) conflicts with order ID "
                        f"mentioned in your message ({text_order_id}). Please specify one order ID."
                    ),
                    "requires_escalation": False,
                    "action_status": "pending",
                    "result_state": "error",
                    "simulated": True,
                    "error": "Conflicting order IDs provided",
                    "status": "order_conflict",
                },
            )

        # Validate & resolve customer (never substitute an unknown/missing customer with demo C001)
        customer, identity_response = _resolve_verified_customer(clean_email, clean_customer_id)
        if identity_response is not None:
            return identity_response

        logger.log("CUSTOMER", "Customer resolved", {"customer_id": customer.get("customer_id")})

        # Resolve order strictly within verified customer's ownership boundary
        product_hint = parsed.get("product_hint")
        explicit_order_id = normalized_req_order_id or text_order_id
        order_resolution = resolve_order_for_customer(
            customer.get("customer_id"),
            product_hint=product_hint,
            allow_inference=True,
            explicit_order_id=explicit_order_id,
        )

        if order_resolution["status"] == "unauthorized_order":
            return JSONResponse(
                status_code=403,
                content={
                    "detail": "Access denied: the specified order does not belong to this customer account.",
                    "decision_type": "reject",
                    "confidence": 1.0,
                    "policy_applied": "order_ownership_validation",
                    "reason": "The specified order ID is not associated with your account.",
                    "explanation": DecisionExplainer.explain_decision(
                        "reject",
                        parsed.get("issue_type", "inquiry"),
                        customer.get("tier", "standard"),
                        1.0,
                        False,
                        "order_ownership_validation",
                    ),
                    "requires_escalation": False,
                    "action_status": "simulated",
                    "result_state": "error",
                    "simulated": True,
                    "error": "Order does not belong to the verified customer",
                    "status": "access_denied",
                },
            )

        order = order_resolution["order"]
        order_inferred = bool(order_resolution["inferred"])
        if order:
            logger.log("ORDER", "Order matched", {
                "order_id": order.get("order_id"),
                "inferred": order_inferred,
            })
        else:
            order_inferred = False

        # Get product data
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

        # Safe handling when product catalog data is missing for non-status policy claims
        if (
            order
            and product_missing
            and parsed.get("issue_type") not in ("order_status", "shipping_inquiry", "refund_status")
        ):
            ticket, inferred = create_dynamic_ticket(
                parsed,
                customer,
                order,
                order_inferred,
                order_resolution=order_resolution,
                explicit_order_id=explicit_order_id,
            )
            return ProcessResponse(
                ticket_id=ticket.get("ticket_id"),
                decision_type="ask_clarification",
                confidence=0.55,
                confidence_reason="Product record could not be verified in the catalog.",
                confidence_breakdown=ConfidenceBreakdown(
                    data_completeness=0.5,
                    policy_clarity=0.1,
                    risk_penalty=0.0,
                    inference_penalty=-0.05 if inferred else 0.0,
                ),
                policy_applied="product_validation",
                reason="Product details for this order could not be verified in the catalog. Please confirm the product details.",
                reasoning_steps=[
                    f"Order verified: {order.get('order_id')}",
                    "Product record missing or unavailable in catalog",
                    "Requesting clarification and manual verification",
                ],
                inferred=inferred,
                inference_used=inferred,
                explanation=DecisionExplainer.explain_decision(
                    "ask_clarification",
                    parsed.get("issue_type", "inquiry"),
                    customer.get("tier", "standard"),
                    0.55,
                    inferred,
                    "product_validation",
                ),
                requires_escalation=True,
                actions=[],
                action_status="pending",
                result_state="needs_info",
                simulated=True,
                order_context={
                    "order_id": order.get("order_id"),
                    "status": order.get("status"),
                    "product_id": order.get("product_id"),
                    "inferred": inferred,
                },
                status="clarification_required",
            )

        # Create dynamic ticket
        ticket, inferred = create_dynamic_ticket(
            parsed,
            customer,
            order,
            order_inferred,
            order_resolution=order_resolution,
            explicit_order_id=explicit_order_id,
        )
        logger.log("TICKET", "Dynamic ticket created", {"ticket_id": ticket.get("ticket_id")})

        # Process through agent brain
        agent = AgentBrain(logger)
        raw_result = await agent.process_ticket(ticket)

        if raw_result.get("status") == "failed":
            logger.log("ERROR", "AgentBrain failed before decision completion", {})
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Internal decision processing failure.",
                    "ticket_id": raw_result.get("ticket_id"),
                    "decision_type": "escalate",
                    "confidence": 0.0,
                    "policy_applied": "error_fallback",
                    "reason": "The request could not be processed cleanly. Please retry or escalate for manual review.",
                    "requires_escalation": True,
                    "action_status": "failed",
                    "result_state": "failed",
                    "simulated": True,
                    "error": "Internal processing failure",
                    "status": "failed",
                },
            )

        # Enforce safety rules
        raw_result = _enforce_safety_rules(raw_result, inferred)

        # Format result
        result = ResultFormatter.format_result(
            raw_result, parsed, customer, order, product, inferred, demo_mode=True
        )

        # Explicit unknown-order clarity when no fraud override or pure policy FAQ matched
        resp_status = result.get("status", "completed")
        resp_error = result.get("error")
        if (
            order_resolution["status"] == "unknown_order"
            and explicit_order_id
            and result.get("policy_applied") != "fraud_detection_policy"
            and not parsed.get("is_policy_question")
        ):
            if result.get("decision_type") != "ask":
                result["decision_type"] = "ask"
                result["confidence"] = 0.40
                result["confidence_reason"] = "Low confidence: specified order ID was not found."
                result["policy_applied"] = "order_validation"
                result["reason"] = (
                    f"Order {explicit_order_id} was not found on your account. "
                    "Please verify the order ID and provide a valid order."
                )
                result["action_status"] = "pending"
                result["result_state"] = "needs_info"
                result["requires_escalation"] = False
            elif (result.get("confidence") or 0) > 0.45:
                result["confidence"] = 0.40
                result["confidence_reason"] = "Low confidence: specified order ID was not found."
            resp_status = "order_not_found"
            resp_error = f"Order {explicit_order_id} not found"

        order_context = (
            {
                "order_id": order.get("order_id"),
                "status": order.get("status"),
                "product_id": order.get("product_id"),
                "inferred": inferred,
            }
            if order
            else None
        )

        # Map to response
        return ProcessResponse(
            ticket_id=result.get("ticket_id"),
            decision_type=result.get("decision_type"),
            confidence=result.get("confidence"),
            confidence_reason=result.get("confidence_reason"),
            confidence_breakdown=ConfidenceBreakdown(
                data_completeness=result.get("confidence_breakdown", {}).get("data_completeness"),
                policy_clarity=result.get("confidence_breakdown", {}).get("policy_clarity"),
                risk_penalty=result.get("confidence_breakdown", {}).get("risk_penalty"),
                inference_penalty=result.get("confidence_breakdown", {}).get("inference_penalty"),
            ) if result.get("confidence_breakdown") else None,
            policy_applied=result.get("policy_applied"),
            reason=result.get("reason"),
            reasoning_steps=result.get("reasoning_steps"),
            inferred=result.get("inferred"),
            inference_used=result.get("inference_used"),
            explanation=result.get("explanation"),
            alternatives=result.get("alternatives"),
            requires_escalation=result.get("requires_escalation"),
            fraud_details=FraudDetails(
                claimed_tier=result.get("fraud_details", {}).get("claimed_tier"),
                actual_tier=result.get("fraud_details", {}).get("actual_tier"),
                fraud_score=result.get("fraud_details", {}).get("fraud_score"),
                fraud_indicators=result.get("fraud_details", {}).get("fraud_indicators"),
            ) if result.get("fraud_details") else None,
            actions=result.get("actions"),
            action_status=result.get("action_status"),
            result_state=result.get("result_state"),
            simulated=result.get("simulated", True),
            processing_time_ms=result.get("processing_time_ms"),
            order_context=order_context,
            error=resp_error,
            status=resp_status,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.log("ERROR", f"API processing error: {type(e).__name__}", {})
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal processing error.",
                "decision_type": "escalate",
                "confidence": 0.0,
                "policy_applied": "error_fallback",
                "reason": "An internal error occurred while processing the request.",
                "requires_escalation": True,
                "action_status": "failed",
                "result_state": "error",
                "simulated": True,
                "error": "Internal processing error",
                "status": "error",
            },
        )


# ─── Startup ─────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=True)
