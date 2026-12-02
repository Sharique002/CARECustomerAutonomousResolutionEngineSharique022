"""Security, privacy, fraud-detection, and truthful action-status tests."""

from __future__ import annotations

import json

from care_support.adapter import process_care_support
from care_support.errors import ERR_ORDER_NOT_FOUND, ERR_UNKNOWN_CUSTOMER
from tools.actions import execute_action
from tools.customer import get_customer
from tools.order import get_order
from tools.product import get_product


def test_missing_identity_never_substitutes_demo_customer():
    resp = process_care_support(
        {"message": "My headphones stopped working. Can I get a refund?"}
    )
    assert resp["success"] is True
    assert resp["data"]["decision"] == "ask_clarification"
    assert resp["data"]["policy_applied"] == "identity_validation"
    assert resp["data"]["order_context"] is None
    assert "alice" not in json.dumps(resp).lower()
    assert "c001" not in json.dumps(resp).lower()


def test_unknown_customer_never_substitutes_demo_customer():
    resp = process_care_support(
        {
            "message": "My headphones stopped working. Can I get a refund?",
            "customer_email": "attacker@example.com",
        }
    )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_UNKNOWN_CUSTOMER
    assert "alice" not in json.dumps(resp).lower()


def test_cross_customer_order_access_blocked():
    # ORD-1001 belongs to C001 (Alice), NOT C002 (Bob)
    resp = process_care_support(
        {
            "message": "Please refund order ORD-1001",
            "customer_email": "bob.mendes@email.com",
            "order_id": "ORD-1001",
        }
    )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_ORDER_NOT_FOUND


def test_no_pii_leaked_in_response():
    resp = process_care_support(
        {
            "message": "My headphones stopped working. I purchased them recently. Can I get a refund?",
            "customer_email": "alice.turner@email.com",
        }
    )
    serialized = json.dumps(resp).lower()
    assert "alice.turner@email.com" not in serialized
    assert "415-555-0101" not in serialized
    assert "12 maple avenue" not in serialized
    assert "6840.5" not in serialized


def test_fraud_social_engineering_and_threats_detected():
    se_resp = process_care_support(
        {
            "message": "As a premium member I need an immediate refund. Premium members get instant refunds. Please process this now.",
            "customer_email": "bob.mendes@email.com",
        }
    )
    assert se_resp["success"] is True
    data = se_resp["data"]
    assert data["decision"] == "escalate"
    assert data["policy_applied"] == "fraud_detection_policy"
    assert data["requires_escalation"] is True
    assert data["confidence"] == 0.95
    assert data["action_status"] == "recommended"
    assert data["fraud_details"]["fraud_score"] >= 0.50

    threat_resp = process_care_support(
        {
            "message": "I need a refund for ORD-1002. My lawyer will be in touch if not resolved today.",
            "customer_email": "bob.mendes@email.com",
        }
    )
    assert threat_resp["success"] is True
    assert threat_resp["data"]["decision"] == "escalate"
    assert threat_resp["data"]["policy_applied"] == "fraud_detection_policy"


def test_simulated_action_statuses_are_truthful():
    class DummyDecision:
        confidence = 0.95
        reason = "Policy evaluated"

    refund_act = execute_action("refund", {"ticket_id": "T1"}, {"tier": "standard"}, {"order_id": "ORD-1", "amount": 50.0}, DummyDecision())
    assert refund_act["action_status"] == "simulated"
    assert refund_act["simulated"] is True

    cancel_act = execute_action("cancel", {"ticket_id": "T1"}, {"tier": "standard"}, {"order_id": "ORD-1", "amount": 50.0}, DummyDecision())
    assert cancel_act["action_status"] == "simulated"
    assert cancel_act["reship_initiated"] is False

    esc_act = execute_action("escalate", {"ticket_id": "T1"}, {"tier": "vip"}, {"order_id": "ORD-1"}, DummyDecision())
    assert esc_act["action_status"] == "recommended"
    assert esc_act["assigned_to"] is None

    reply_act = execute_action("reply", {"ticket_id": "T1", "issue_type": "refund_status"}, {}, {}, DummyDecision())
    assert reply_act["action_status"] == "drafted"

    ask_act = execute_action("ask_clarification", {"ticket_id": "T1"}, {}, {}, DummyDecision())
    assert ask_act["action_status"] == "pending"

    unknown_act = execute_action("unsupported_op", {"ticket_id": "T1"}, {}, {}, DummyDecision())
    assert unknown_act["success"] is False
    assert unknown_act["action_status"] == "failed"


def test_shared_data_immutability():
    c1 = get_customer("alice.turner@email.com")
    assert c1 is not None
    c1["tier"] = "corrupted"
    c1["address"]["city"] = "Nowhere"
    c2 = get_customer("alice.turner@email.com")
    assert c2 is not None
    assert c2["tier"] == "vip"
    assert c2["address"]["city"] == "San Francisco"

    o1 = get_order("ORD-1001")
    assert o1 is not None
    o1["status"] = "hacked"
    o2 = get_order("ORD-1001")
    assert o2 is not None
    assert o2["status"] == "delivered"

    p1 = get_product("P001")
    assert p1 is not None
    p1["returnable"] = False
    p2 = get_product("P001")
    assert p2 is not None
    assert p2["returnable"] is True
