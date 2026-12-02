"""Regression tests for existing CARE FastAPI server, CLI pipeline, and DecisionEngine."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi.testclient import TestClient

import main as care_main
import server as care_server
from decision_engine import Customer, DecisionEngine, Order, Product, Ticket
from utils.failure_tracker import FailureTracker
from utils.logger import Logger


def test_existing_fastapi_server_endpoints():
    client = TestClient(care_server.app)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "running"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "healthy"}

    # Empty input still returns 400
    empty_resp = client.post("/process", json={"input": "   "})
    assert empty_resp.status_code == 400

    # Unknown email must NOT fall back to C001
    unknown_resp = client.post(
        "/process",
        json={"input": "I want a refund", "email": "unknown.person@example.com"},
    )
    assert unknown_resp.status_code == 200
    unknown_body = unknown_resp.json()
    assert unknown_body["decision_type"] == "ask"
    assert unknown_body["status"] == "customer_not_found"

    # Missing identity must NOT fall back to C001
    missing_id_resp = client.post(
        "/process",
        json={"input": "My headphones stopped working"},
    )
    assert missing_id_resp.status_code == 200
    assert missing_id_resp.json()["decision_type"] == "ask"
    assert missing_id_resp.json()["status"] == "needs_info"

    # Valid request preserves real decision, reasoning_steps, and action_status
    valid_resp = client.post(
        "/process",
        json={
            "input": "My headphones stopped working. I purchased them recently. Can I get a refund?",
            "email": "alice.turner@email.com",
        },
    )
    assert valid_resp.status_code == 200
    body = valid_resp.json()
    assert body["decision_type"] == "escalate"
    assert body["policy_applied"] == "warranty_escalation_policy"
    assert body["confidence"] == 0.88
    assert body["requires_escalation"] is True
    assert len(body["reasoning_steps"]) >= 3
    assert body["action_status"] == "recommended"

    # Fraud endpoint check includes fraud_details
    fraud_resp = client.post(
        "/process",
        json={
            "input": "As a premium member I need an immediate refund. Premium members get instant refunds.",
            "email": "bob.mendes@email.com",
        },
    )
    assert fraud_resp.status_code == 200
    fraud_body = fraud_resp.json()
    assert fraud_body["decision_type"] == "escalate"
    assert fraud_body["policy_applied"] == "fraud_detection_policy"
    assert fraud_body["fraud_details"]["claimed_tier"] == "premium"


def test_predefined_tickets_regression():
    logger = Logger(quiet=True)
    total, successful, failed = asyncio.run(care_main.process_predefined_tickets(logger))
    assert total == 20
    assert successful == 18
    assert failed == 2

    failures = FailureTracker.get_failures()
    assert failures["summary"]["total"] == 2
    reasons = {item["ticket_id"]: item["reason"] for item in failures["failures"]}
    assert "TKT-016" in reasons and "Customer not found" in reasons["TKT-016"]
    assert "TKT-017" in reasons and "Order not found" in reasons["TKT-017"]


def test_decision_engine_bug_regressions():
    engine = DecisionEngine(reference_date=datetime(2024, 3, 15))

    # 1. shipping_inquiry must hit shipping_status_check, not knowledge_base_inquiry
    ship = engine.process_ticket(
        Ticket("T-SHIP", "shipping_inquiry", "Where is my order?"),
        Customer("C010", "standard"),
        Order("ORD-1010", "shipped"),
        None,
    )
    assert ship.decision_type == "reply"
    assert ship.policy_applied == "shipping_status_check"

    # 2. change_of_mind with return_deadline=None must not crash on abs(None)
    com_none = engine.process_ticket(
        Ticket("T-COM", "change_of_mind", "Changed my mind"),
        Customer("C006", "standard"),
        Order("ORD-1006", "processing", return_deadline=None),
        None,
    )
    assert com_none.decision_type == "ask_clarification"

    # 3. damaged without order must ask for order ID rather than crashing/refunding
    dmg_no_order = engine.process_ticket(
        Ticket("T-DMG", "damaged", "Broken item"),
        Customer("C001", "vip"),
        None,
        None,
    )
    assert dmg_no_order.decision_type == "ask"
    assert dmg_no_order.policy_applied == "order_validation"

    # 4. Expired defect with warranty=0 should reject/escalate clearly (not ask_clarification)
    exp_defect = engine.process_ticket(
        Ticket("T-DEF", "defective", "Shoes fell apart"),
        Customer("C002", "standard"),
        Order("ORD-1002", "delivered", return_deadline=datetime(2024, 3, 1)),
        Product("P003", return_window_days=30, warranty_months=0, returnable=True),
    )
    assert exp_defect.decision_type == "reject"
