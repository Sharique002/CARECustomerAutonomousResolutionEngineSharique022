"""Regression tests covering independent acceptance audit findings in CARE core and ResultFormatter."""

from __future__ import annotations

from datetime import datetime
from fastapi.testclient import TestClient

import server as care_server
from care_support.adapter import process_care_support
from decision_engine import Customer, DecisionEngine, Order, Product, Ticket
from utils.result_formatter import ResultFormatter


def _assert_single_action_consistency(data: dict, expected_decision: str, expected_action: str, expected_status: str, expected_esc: bool):
    assert data["decision"] == expected_decision
    assert data["action_status"] == expected_status
    assert data["requires_escalation"] is expected_esc
    assert [a["action"] for a in data["actions"]] == [expected_action]
    assert data["actions"][0]["action_status"] == expected_status
    assert isinstance(data["customer_message"], str) and len(data["customer_message"].strip()) > 0


def test_refund_status_request_from_registered_product_customer():
    resp = process_care_support(
        {
            "message": "What is my refund status?",
            "customer_email": "henry.marsh@email.com",
            "order_id": "ORD-1008",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    _assert_single_action_consistency(data, "reply", "reply", "drafted", False)
    assert data["policy_applied"] == "return_policy"
    assert "no refund has been processed" in data["customer_message"].lower()

    # FastAPI explanation consistency
    client = TestClient(care_server.app)
    http_resp = client.post(
        "/process",
        json={"input": "What is my refund status for ORD-1008?", "email": "henry.marsh@email.com"},
    )
    assert http_resp.status_code == 200
    body = http_resp.json()
    assert body["decision_type"] == "reply"
    assert body["action_status"] == "drafted"
    assert body["requires_escalation"] is False
    assert "REPLY" in body["explanation"]


def test_greeting_from_vip_customer():
    resp = process_care_support(
        {
            "message": "hi",
            "customer_email": "alice.turner@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    _assert_single_action_consistency(data, "ask_clarification", "ask_clarification", "pending", False)
    assert "details" in data["customer_message"].lower()


def test_greeting_and_refund_status_from_vip_preapproved_customer():
    greeting = process_care_support(
        {
            "message": "hi",
            "customer_email": "emma.collins@email.com",
        }
    )
    assert greeting["success"] is True
    g_data = greeting["data"]
    _assert_single_action_consistency(g_data, "ask_clarification", "ask_clarification", "pending", False)
    assert all(a["action"] != "refund" for a in g_data["actions"])

    status_resp = process_care_support(
        {
            "message": "What is my refund status?",
            "customer_email": "emma.collins@email.com",
            "order_id": "ORD-1005",
        }
    )
    assert status_resp["success"] is True
    s_data = status_resp["data"]
    _assert_single_action_consistency(s_data, "reply", "reply", "drafted", False)
    assert "no refund has been processed" in s_data["customer_message"].lower()

    bare_refund = process_care_support(
        {
            "message": "Can I get a refund please?",
            "customer_email": "emma.collins@email.com",
            "order_id": "ORD-1005",
        }
    )
    assert bare_refund["success"] is True
    b_data = bare_refund["data"]
    _assert_single_action_consistency(b_data, "ask_clarification", "ask_clarification", "pending", False)
    assert "clarify" in b_data["customer_message"].lower()


def test_genuine_refund_request_from_eligible_customer():
    vip_eligible = process_care_support(
        {
            "message": "I'd like to return order ORD-1005, changed my mind.",
            "customer_email": "emma.collins@email.com",
        }
    )
    assert vip_eligible["success"] is True
    v_data = vip_eligible["data"]
    _assert_single_action_consistency(v_data, "refund", "refund", "simulated", False)
    assert v_data["policy_applied"] == "vip_override_policy"
    assert "refund approved" in v_data["customer_message"].lower()

    engine = DecisionEngine(reference_date=datetime(2024, 3, 15))
    in_window = engine.process_ticket(
        Ticket("T-ELIG", "change_of_mind", "Changed my mind"),
        Customer("C002", "standard"),
        Order("ORD-1002", "delivered", return_deadline=datetime(2024, 3, 19)),
        Product("P006", return_window_days=15, warranty_months=12, returnable=True),
    )
    assert in_window.decision_type == "refund"
    assert in_window.requires_escalation is False
    assert "approved" in in_window.reason.lower()


def test_genuine_refund_request_from_ineligible_customer():
    expired = process_care_support(
        {
            "message": "I changed my mind and don't like my smart watch. Can I return it?",
            "customer_email": "bob.mendes@email.com",
        }
    )
    assert expired["success"] is True
    e_data = expired["data"]
    _assert_single_action_consistency(e_data, "reject", "reject", "simulated", False)
    assert "expired" in e_data["customer_message"].lower()

    engine = DecisionEngine(reference_date=datetime(2024, 3, 15))
    non_ret = engine.process_ticket(
        Ticket("T-INELIG", "change_of_mind", "Changed my mind"),
        Customer("C002", "standard"),
        Order("ORD-1002", "delivered", return_deadline=datetime(2024, 3, 19)),
        Product("P999", return_window_days=30, warranty_months=0, returnable=False),
    )
    assert non_ret.decision_type == "reject"
    assert non_ret.requires_escalation is False
    assert "non-returnable" in non_ret.reason.lower()


def test_low_confidence_inferred_refund_clears_stale_refund_actions():
    formatted = ResultFormatter.format_result(
        base_result={
            "ticket_id": "T-INF-REFUND",
            "status": "completed",
            "decision": "refund",
            "confidence": 0.65,
            "escalated": False,
            "policy_applied": "return_policy",
            "reason": "Within return window. Return/refund approved.",
            "reasoning_steps": ["Order inferred", "Tentative refund approved"],
            "actions": [
                {
                    "action": "refund",
                    "result": {
                        "success": True,
                        "status": "simulated",
                        "action": "refund",
                        "action_status": "simulated",
                        "simulated": True,
                        "order_id": "ORD-1002",
                        "amount": 249.99,
                    },
                }
            ],
        },
        parsed_input={"issue_type": "change_of_mind", "intent": "refund_request", "confidence": 0.65},
        customer={"customer_id": "C002", "tier": "standard"},
        order={"order_id": "ORD-1002", "status": "delivered"},
        product={"product_id": "P006", "return_window_days": 15, "warranty_months": 12, "returnable": True},
        inferred=True,
    )
    assert formatted["decision_type"] == "ask_clarification"
    assert formatted["action_status"] == "pending"
    assert formatted["requires_escalation"] is False
    assert [a["action"] for a in formatted["actions"]] == ["ask_clarification"]
    assert formatted["actions"][0]["result"]["action_status"] == "pending"
    assert "insufficient confidence" in formatted["reason"].lower()
    assert "ASK_CLARIFICATION" in formatted["explanation"]


def test_low_confidence_inferred_reply_clears_stale_reply_actions():
    resp = process_care_support(
        {
            "message": "It is not what I wanted",
            "customer_email": "bob.mendes@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    _assert_single_action_consistency(data, "ask_clarification", "ask_clarification", "pending", False)
    assert data["inferred"] is True
    assert "insufficient confidence" in data["customer_message"].lower()

    client = TestClient(care_server.app)
    http_resp = client.post(
        "/process",
        json={"input": "It is not what I wanted", "email": "bob.mendes@email.com"},
    )
    assert http_resp.status_code == 200
    body = http_resp.json()
    assert body["decision_type"] == "ask_clarification"
    assert body["action_status"] == "pending"
    assert body["requires_escalation"] is False
    assert [a["action"] for a in body["actions"]] == ["ask_clarification"]
    assert "ASK_CLARIFICATION" in body["explanation"]


def test_clarification_after_conflicting_intent():
    resp = process_care_support(
        {
            "message": "Should I cancel my order ORD-1006 or return it for a refund? Cannot decide",
            "customer_email": "frank.osei@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    _assert_single_action_consistency(data, "ask_clarification", "ask_clarification", "pending", False)
    assert "details" in data["customer_message"].lower()


def test_refund_decision_with_missing_order():
    engine = DecisionEngine(reference_date=datetime(2024, 3, 15))
    out = engine.process_ticket(
        Ticket("T-MISS-ORD", "damaged", "Broken on arrival"),
        Customer("C005", "vip", "VIP pre-approved management exception"),
        None,
        None,
    )
    assert out.decision_type == "ask"
    assert out.policy_applied == "order_validation"
    assert out.requires_escalation is False
    assert "order id required" in out.reason.lower()

    resp = process_care_support(
        {
            "message": "My smart watch stopped working, I want a refund",
            "customer_email": "frank.osei@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    _assert_single_action_consistency(data, "ask", "ask", "pending", False)
    assert data["order_context"] is None


def test_escalation_with_low_confidence_preserved():
    formatted = ResultFormatter.format_result(
        base_result={
            "ticket_id": "T-ESC-LOW",
            "status": "completed",
            "decision": "escalate",
            "confidence": 0.62,
            "escalated": True,
            "policy_applied": "warranty_escalation_policy",
            "reason": "Defect claim requires specialist review.",
            "reasoning_steps": ["Escalated despite lower confidence"],
            "actions": [
                {
                    "action": "escalate",
                    "result": {
                        "success": True,
                        "status": "recommended",
                        "action": "escalate",
                        "action_status": "recommended",
                        "simulated": True,
                        "order_id": "ORD-1001",
                    },
                }
            ],
        },
        parsed_input={"issue_type": "defective", "intent": "refund_request", "confidence": 0.5},
        customer={"customer_id": "C001", "tier": "vip"},
        order={"order_id": "ORD-1001", "status": "delivered"},
        product={"product_id": "P001", "return_window_days": 30, "warranty_months": 12, "returnable": True},
        inferred=True,
    )
    assert formatted["decision_type"] == "escalate"
    assert formatted["action_status"] == "recommended"
    assert formatted["requires_escalation"] is True
    assert [a["action"] for a in formatted["actions"]] == ["escalate"]
    assert "ESCALATE" in formatted["explanation"]
