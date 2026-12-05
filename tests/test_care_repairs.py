"""Comprehensive regression and acceptance tests for CARE engineering repairs."""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ANNA_EXECUTA_ROOT = ROOT / "anna-integration" / "executas"
if str(ANNA_EXECUTA_ROOT) not in sys.path:
    sys.path.insert(0, str(ANNA_EXECUTA_ROOT))

import server as care_server
from care_support.adapter import process_care_support
from decision_engine import Customer, DecisionEngine, Order, Product, Ticket
from utils.confidence_calculator import ConfidenceCalculator
from utils.dynamic_helpers import create_dynamic_ticket, resolve_order_for_customer
from utils.input_parser import parse_user_input
from utils.result_formatter import ResultFormatter


# ─── Issue A: Input Parser & Intent Classification ───────────────────────────


def test_order_status_phrasings_parse_accurately():
    status_queries = [
        "Can you check my order status?",
        "Has my order been delivered?",
        "Is my order still processing?",
        "Can I track my order?",
        "I want an update on my order.",
        "What is my order status?",
        "What is the current status of ORD-1008?",
        "Has ORD-1008 shipped?",
        "Is ORD-1008 delivered?",
        "Check ORD-9999.",
    ]
    for query in status_queries:
        parsed = parse_user_input(query)
        assert parsed["issue_type"] == "order_status", f"Failed on: {query} -> {parsed}"
        assert parsed["intent"] == "order_status_inquiry"
        assert parsed["confidence"] >= 0.75


def test_refund_status_and_shipping_remain_distinct():
    refund_status = parse_user_input("What is my refund status for ORD-1008?")
    assert refund_status["issue_type"] == "refund_status"
    assert refund_status["order_id_hint"] == "ORD-1008"

    shipping = parse_user_input("Where is my order?")
    assert shipping["issue_type"] == "shipping_inquiry"


def test_contractions_negations_conflicts_and_length_inflation():
    negated = parse_user_input("It is not damaged, can you check my order status for ORD-1008?")
    assert negated["issue_type"] == "order_status"

    contraction_cancel = parse_user_input("I don't want it to ship — please cancel my order")
    assert contraction_cancel["issue_type"] == "cancellation"

    conflicting = parse_user_input("Should I cancel my order or keep it? I can't decide.")
    assert conflicting["is_conflicting"] is True
    assert conflicting["issue_type"] == "ask_clarification"

    # Repeating filler words must NOT inflate parser confidence into an actionable decision
    bloated_vague = parse_user_input("hello " * 40 + "help")
    assert bloated_vague["issue_type"] == "ask_clarification"
    assert bloated_vague["confidence"] < 0.7


# ─── Issue B & C: Strict Order Resolution & Ownership Boundaries ─────────────


def test_resolve_order_ownership_and_ambiguity_rules():
    # Exact match within customer account
    matched = resolve_order_for_customer("C008", explicit_order_id="ORD-1008")
    assert matched["status"] == "matched"
    assert matched["inferred"] is False
    assert matched["order"]["order_id"] == "ORD-1008"

    # Cross-customer access must be flagged unauthorized with no order leaked
    unauth = resolve_order_for_customer("C008", explicit_order_id="ORD-1001")
    assert unauth["status"] == "unauthorized_order"
    assert unauth["order"] is None

    # Nonexistent order ID must report unknown_order, never substitute another order
    unknown = resolve_order_for_customer("C008", explicit_order_id="ORD-9999")
    assert unknown["status"] == "unknown_order"
    assert unknown["order"] is None

    # Multi-order customer without hint or ID must NOT guess blindly
    multi = resolve_order_for_customer("C008")
    assert multi["status"] == "multiple_orders"
    assert multi["order"] is None
    assert sorted(multi["candidate_order_ids"]) == ["ORD-1008", "ORD-1014"]

    # Product hint resolves multi-order account accurately
    hinted = resolve_order_for_customer("C001", product_hint="headphones")
    assert hinted["status"] == "matched"
    assert hinted["inferred"] is False
    assert hinted["order"]["order_id"] == "ORD-1001"

    # Single-order customer permits explicit inferred lookup
    single = resolve_order_for_customer("C010")
    assert single["status"] == "matched"
    assert single["inferred"] is True
    assert single["order"]["order_id"] == "ORD-1010"


def test_create_dynamic_ticket_preserves_validated_explicit_intent():
    parsed = {
        "raw_text": "Status please",
        "issue_type": "order_status",
        "intent": "order_status_inquiry",
        "confidence": 0.55,
        "order_id_hint": "ORD-1008",
        "urgency": "normal",
        "is_conflicting": False,
        "is_ambiguous": False,
    }
    ticket, inferred = create_dynamic_ticket(
        parsed,
        {"customer_id": "C008", "tier": "standard", "email": "henry.marsh@email.com"},
        {"order_id": "ORD-1008", "product_id": "P007", "status": "delivered"},
        inferred=False,
        explicit_order_id="ORD-1008",
    )
    assert ticket["issue_type"] == "order_status"
    assert inferred is False


# ─── Issue D & E: Decision Engine Status Truth & ResultFormatter States ──────


def test_decision_engine_status_truth_for_all_order_states():
    engine = DecisionEngine(reference_date=datetime(2024, 3, 15))

    delivered = engine.process_ticket(
        Ticket("T-1", "order_status", "What is the current status of ORD-1008?"),
        Customer("C008", "standard"),
        Order("ORD-1008", "delivered", order_date="2024-03-06", delivery_date="2024-03-08"),
        None,
    )
    assert delivered.decision_type == "reply"
    assert delivered.policy_applied == "order_status_check"
    assert "delivered" in delivered.reason.lower()
    assert "2024-03-08" in delivered.reason
    assert "tracking information provided" not in delivered.reason.lower()

    processing = engine.process_ticket(
        Ticket("T-2", "order_status", "Is my order still processing?"),
        Customer("C004", "standard"),
        Order("ORD-1004", "processing", order_date="2024-03-14"),
        None,
    )
    assert processing.decision_type == "reply"
    assert processing.policy_applied == "order_status_check"
    assert "processing" in processing.reason.lower()
    assert "not shipped yet" in processing.reason.lower()

    shipped_shipping = engine.process_ticket(
        Ticket("T-3", "shipping_inquiry", "Where is my order?"),
        Customer("C010", "standard"),
        Order("ORD-1010", "shipped", notes="Tracking: TRK-88291"),
        None,
    )
    assert shipped_shipping.decision_type == "reply"
    assert shipped_shipping.policy_applied == "shipping_status_check"
    assert "trk-88291" in shipped_shipping.reason.lower()


def test_result_formatter_preserves_inferred_status_and_reports_result_state():
    formatted = ResultFormatter.format_result(
        base_result={
            "ticket_id": "T-STATUS-INF",
            "status": "completed",
            "decision": "reply",
            "confidence": 0.90,
            "escalated": False,
            "policy_applied": "order_status_check",
            "reason": "Order ORD-1004 is currently processing and has not shipped yet.",
            "reasoning_steps": ["Order ORD-1004 status lookup -> processing"],
            "actions": [
                {
                    "action": "reply",
                    "result": {
                        "success": True,
                        "status": "drafted",
                        "action": "reply",
                        "action_status": "drafted",
                        "simulated": True,
                    },
                }
            ],
            "processing_time_ms": 4.2,
        },
        parsed_input={"issue_type": "order_status", "intent": "order_status_inquiry", "confidence": 0.65},
        customer={"customer_id": "C004", "tier": "standard"},
        order={"order_id": "ORD-1004", "status": "processing"},
        product={"product_id": "P004", "return_window_days": 30, "warranty_months": 12, "returnable": True},
        inferred=True,
    )
    assert formatted["decision_type"] == "reply"
    assert formatted["policy_applied"] == "order_status_check"
    assert formatted["result_state"] == "completed"
    assert formatted["simulated"] is True

    # Ensure both product_hint and order_id_hint together keep full data completeness (1.0)
    both_hints = ConfidenceCalculator.calculate_breakdown(
        parsed_input={"issue_type": "defective", "product_hint": "headphones", "order_id_hint": "ORD-1001"},
        customer={"customer_id": "C001", "tier": "vip"},
        order={"order_id": "ORD-1001", "status": "delivered"},
        product={"product_id": "P001", "returnable": True},
        inferred=False,
    )
    assert both_hints["confidence_breakdown"]["data_completeness"] == 1.0


# ─── Issue G & H + Acceptance Scenarios 1–8 via FastAPI TestClient ──────────


def test_acceptance_scenarios_via_fastapi():
    client = TestClient(care_server.app)

    # Scenario 1: Exact Order Status Inquiry (Delivered Order ORD-1008)
    s1 = client.post(
        "/process",
        json={
            "input": "What is the current status of my order ORD-1008?",
            "email": "henry.marsh@email.com",
        },
    )
    assert s1.status_code == 200
    d1 = s1.json()
    assert d1["decision_type"] == "reply"
    assert d1["policy_applied"] == "order_status_check"
    assert "delivered" in d1["reason"].lower()
    assert "2024-03-08" in d1["reason"]
    assert d1["result_state"] == "completed"
    assert d1["simulated"] is True
    assert d1["processing_time_ms"] is not None and d1["processing_time_ms"] >= 0
    assert d1["order_context"]["order_id"] == "ORD-1008"
    assert d1["order_context"]["status"] == "delivered"

    # Scenario 2: Where is my order ORD-1008? (delivered, must not lie about active shipping)
    s2 = client.post(
        "/process",
        json={
            "input": "Where is my order ORD-1008?",
            "email": "henry.marsh@email.com",
        },
    )
    assert s2.status_code == 200
    d2 = s2.json()
    assert d2["decision_type"] == "reply"
    assert d2["policy_applied"] == "shipping_status_check"
    assert "delivered" in d2["reason"].lower()

    # Single-order processing status check (Frank Osei C006 -> ORD-1006)
    proc_resp = client.post(
        "/process",
        json={
            "input": "Is my order still processing?",
            "email": "frank.osei@email.com",
        },
    )
    assert proc_resp.status_code == 200
    proc_data = proc_resp.json()
    assert proc_data["decision_type"] == "reply"
    assert proc_data["policy_applied"] == "order_status_check"
    assert "processing" in proc_data["reason"].lower()
    assert proc_data["order_context"]["order_id"] == "ORD-1006"

    # Scenario 3: Multi-Order Ambiguity (no order_id -> ask specifying candidate IDs)
    s3 = client.post(
        "/process",
        json={
            "input": "What is the current status of my order?",
            "email": "henry.marsh@email.com",
        },
    )
    assert s3.status_code == 200
    d3 = s3.json()
    assert d3["decision_type"] == "ask"
    assert d3["policy_applied"] == "order_validation"
    assert "ORD-1008" in d3["reason"] and "ORD-1014" in d3["reason"]
    assert d3["result_state"] == "needs_info"
    assert d3["order_context"] is None

    # Scenario 4: Unknown Order ID ORD-9999
    s4 = client.post(
        "/process",
        json={
            "input": "Check ORD-9999.",
            "email": "henry.marsh@email.com",
        },
    )
    assert s4.status_code == 200
    d4 = s4.json()
    assert d4["decision_type"] == "ask"
    assert d4["status"] == "order_not_found"
    assert d4["result_state"] == "needs_info"
    assert "ORD-9999" in d4["reason"]

    # Scenario 5: Unauthorized Cross-Customer Ownership Attempt (403, zero PII/order leaks)
    s5 = client.post(
        "/process",
        json={
            "input": "What is the status of ORD-1001?",
            "email": "henry.marsh@email.com",
        },
    )
    assert s5.status_code == 403
    d5 = s5.json()
    assert d5["status"] == "access_denied"
    assert d5["policy_applied"] == "order_ownership_validation"
    assert d5["result_state"] == "error"
    body_text = s5.text.lower()
    assert "alice" not in body_text
    assert "c001" not in body_text
    assert "headphones" not in body_text

    # Scenario 7: Conflicting / Greeting / Clarification Flow
    s7 = client.post(
        "/process",
        json={
            "input": "Should I cancel ORD-1014 or return it? Cannot decide.",
            "email": "henry.marsh@email.com",
        },
    )
    assert s7.status_code == 200
    d7 = s7.json()
    assert d7["decision_type"] == "ask_clarification"
    assert d7["action_status"] == "pending"
    assert d7["result_state"] == "needs_info"

    # Scenario 8: Fraud & VIP Protection (no false VIP refund on status or greeting)
    vip_status = client.post(
        "/process",
        json={
            "input": "What is the current status of my order?",
            "email": "emma.collins@email.com",
            "order_id": "ORD-1005",
        },
    )
    assert vip_status.status_code == 200
    vs_data = vip_status.json()
    assert vs_data["decision_type"] == "reply"
    assert vs_data["policy_applied"] == "order_status_check"
    assert "delivered" in vs_data["reason"].lower()

    # Identity mismatch (email vs different customer_id -> 400)
    mismatch = client.post(
        "/process",
        json={
            "input": "Check ORD-1008",
            "email": "henry.marsh@email.com",
            "customer_id": "C001",
        },
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["status"] == "identity_mismatch"

    # Conflicting order_id field vs message text -> 400
    order_conflict = client.post(
        "/process",
        json={
            "input": "Check ORD-1008",
            "email": "henry.marsh@email.com",
            "order_id": "ORD-1014",
        },
    )
    assert order_conflict.status_code == 400
    assert order_conflict.json()["status"] == "order_conflict"

    # Invalid order_id format -> 400
    bad_oid = client.post(
        "/process",
        json={
            "input": "Check my order",
            "email": "henry.marsh@email.com",
            "order_id": "DROP TABLE orders;",
        },
    )
    assert bad_oid.status_code == 400


def test_server_internal_failure_sanitized_and_cors_restricted(monkeypatch):
    client = TestClient(care_server.app)

    # CORS allows Vercel production frontend & localhost, rejects untrusted origins
    allowed_preflight = client.options(
        "/process",
        headers={
            "Origin": "https://care-frontend-five.vercel.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed_preflight.status_code == 200
    assert allowed_preflight.headers.get("access-control-allow-origin") == "https://care-frontend-five.vercel.app"

    for allowed_anna in (
        "https://anna.ai",
        "https://anna.partners",
        "https://apps.anna.partners",
        "https://studio.app.anna.ai",
    ):
        anna_preflight = client.options(
            "/process",
            headers={
                "Origin": allowed_anna,
                "Access-Control-Request-Method": "POST",
            },
        )
        assert anna_preflight.status_code == 200
        assert anna_preflight.headers.get("access-control-allow-origin") == allowed_anna

    for blocked_origin in (
        "https://evil.example.com",
        "https://fakeanna.ai",
        "https://evil-anna.partners",
        "https://anna.ai.evil.com",
        "https://-bad.anna.ai",
        "https://bad-.anna.partners",
        "http://apps.anna.ai",
        "https://apps.anna.ai:8443",
        "null",
        "*",
    ):
        blocked_preflight = client.options(
            "/process",
            headers={
                "Origin": blocked_origin,
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in blocked_preflight.headers, blocked_origin

    # Overly broad or malformed CARE_CORS_ORIGIN_REGEX env overrides must fall back safely
    assert care_server._resolve_cors_origin_regex(".*") == care_server._DEFAULT_CORS_ORIGIN_REGEX
    assert care_server._resolve_cors_origin_regex("^https://[a-z.]+$") == care_server._DEFAULT_CORS_ORIGIN_REGEX
    assert care_server._resolve_cors_origin_regex("[invalid") == care_server._DEFAULT_CORS_ORIGIN_REGEX

    # Internal crash must return HTTP 500 with NO stack trace or local file paths
    async def boom(self, ticket):
        raise RuntimeError(r"Secret path D:\sensitive\db_password=supersecret")

    monkeypatch.setattr(care_server.AgentBrain, "process_ticket", boom)
    err_resp = client.post(
        "/process",
        json={"input": "Check ORD-1008", "email": "henry.marsh@email.com"},
    )
    assert err_resp.status_code == 500
    err_body = err_resp.json()
    assert err_body["status"] == "error"
    assert err_body["result_state"] == "error"
    assert "supersecret" not in err_resp.text
    assert "RuntimeError" not in err_resp.text


def test_anna_adapter_order_status_parity():
    resp = process_care_support(
        {
            "message": "What is the current status of my order?",
            "customer_email": "henry.marsh@email.com",
            "order_id": "ORD-1008",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    assert data["decision"] == "reply"
    assert data["policy_applied"] == "order_status_check"
    assert "delivered" in data["customer_message"].lower()
    assert data["order_context"]["order_id"] == "ORD-1008"
