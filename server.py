"""
CARE — Customer Autonomous Resolution Engine
Web API Server (FastAPI)
Serves the CARE agent as a REST API for the Next.js frontend.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional

from agent.brain import AgentBrain
from utils.logger import Logger
from utils.input_parser import parse_user_input
from utils.dynamic_helpers import (
    get_customer_by_email,
    get_customer_by_id,
    find_relevant_order,
    create_dynamic_ticket,
    validate_user_input,
    normalize_policy_name,
    generate_reasoning,
    get_product,
)
from utils.confidence_calculator import ConfidenceCalculator
from utils.result_formatter import ResultFormatter

# ─── App ─────────────────────────────────────────────────────

app = FastAPI(
    title="CARE API",
    description="Customer Autonomous Resolution Engine — REST API",
    version="1.0.0",
)

# ─── CORS (restricted to configured frontend/dev origins) ──────

_DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5180",
    "http://127.0.0.1:5180",
]
_env_origins = os.environ.get("CARE_CORS_ORIGINS", "").strip()
_ALLOWED_ORIGINS = (
    [o.strip() for o in _env_origins.split(",") if o.strip()]
    if _env_origins
    else _DEFAULT_CORS_ORIGINS
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# ─── Request / Response Models ───────────────────────────────


class ProcessRequest(BaseModel):
    input: str = Field(..., description="Natural language customer message")
    email: Optional[str] = Field(None, description="Customer email address")
    customer_id: Optional[str] = Field(None, description="Customer ID (alternative to email)")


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


@app.post("/process", response_model=ProcessResponse)
async def process_ticket(request: ProcessRequest):
    """
    Process a customer support request through the CARE agent pipeline.

    Accepts natural language input and optionally an email / customer ID.
    Returns the agent's decision, confidence, policy, and reasoning.
    """
    logger = Logger()

    try:
        user_text = request.input.strip()
        email = request.email
        customer_id = request.customer_id

        if not user_text:
            raise HTTPException(status_code=400, detail="Input text is required")

        # Parse user input
        parsed = parse_user_input(user_text)
        logger.log("INPUT", "User input parsed (API)", {
            "issue_type": parsed.get("issue_type"),
            "intent": parsed.get("intent"),
        })

        # Validate & resolve customer (never substitute an unknown/missing customer with demo C001)
        clean_email = email.strip() if isinstance(email, str) and email.strip() else None
        clean_customer_id = customer_id.strip() if isinstance(customer_id, str) and customer_id.strip() else None

        if not clean_email and not clean_customer_id:
            return ProcessResponse(
                decision_type="ask",
                confidence=0.5,
                policy_applied="identity_validation",
                reason="Customer identification is required. Please provide a registered email address or customer ID.",
                explanation="To verify your account and check order eligibility, please enter your registered email address or customer ID.",
                requires_escalation=False,
                action_status="pending",
                status="needs_info",
            )

        is_valid, validation_error = validate_user_input(clean_email, clean_customer_id)
        if not is_valid:
            return ProcessResponse(
                decision_type="ask",
                confidence=0.5,
                policy_applied="identity_validation",
                reason="Customer account could not be verified. Please provide a valid registered email or customer ID.",
                explanation="No matching customer account was found for the provided identification.",
                requires_escalation=False,
                action_status="pending",
                error=validation_error.replace("ERROR: ", ""),
                status="customer_not_found",
            )

        customer = get_customer_by_email(clean_email) if clean_email else get_customer_by_id(clean_customer_id)
        if not customer:
            return ProcessResponse(
                decision_type="ask",
                confidence=0.5,
                policy_applied="identity_validation",
                reason="Customer not found. Please provide a valid email or customer ID.",
                requires_escalation=False,
                action_status="pending",
                error="Customer not found",
                status="customer_not_found",
            )

        logger.log("CUSTOMER", "Customer resolved", {"customer_id": customer.get("customer_id")})

        # Find relevant order
        product_hint = parsed.get("product_hint")
        explicit_order_id = parsed.get("order_id_hint")
        order, order_inferred = find_relevant_order(
            customer.get("customer_id"),
            product_hint,
            allow_inference=True,
            explicit_order_id=explicit_order_id,
        )

        if order:
            logger.log("ORDER", "Order matched", {
                "order_id": order.get("order_id"),
                "inferred": order_inferred,
            })
        else:
            order_inferred = False

        # Get product data
        product = None
        if order:
            product = get_product(order.get("product_id"))

        # Create dynamic ticket
        ticket, inferred = create_dynamic_ticket(parsed, customer, order, order_inferred)
        logger.log("TICKET", "Dynamic ticket created", {"ticket_id": ticket.get("ticket_id")})

        # Process through agent brain
        agent = AgentBrain(logger)
        result = await agent.process_ticket(ticket)

        # Enforce safety rules
        result = _enforce_safety_rules(result, inferred)

        # Format result
        result = ResultFormatter.format_result(
            result, parsed, customer, order, product, inferred, demo_mode=True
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
            error=result.get("error"),
            status=result.get("status", "completed"),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.log("ERROR", f"API processing error: {type(e).__name__}", {})
        return ProcessResponse(
            decision_type="escalate",
            confidence=0.5,
            reason="An error occurred during processing. Escalating for manual review.",
            requires_escalation=True,
            action_status="recommended",
            error="Internal processing error",
            status="error",
        )


# ─── Startup ─────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=True)
