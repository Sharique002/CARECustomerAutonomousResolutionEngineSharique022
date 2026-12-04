"""Phase 2 Production Hardening automated tests: vague intents, confidence calibration, 403 security, and regressions."""

from __future__ import annotations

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
from utils.confidence_calculator import ConfidenceCalculator
from utils.input_parser import parse_user_input


# ─── Task 1: Vague Intent Detection & Genuine General Questions ──────────────


def test_vague_inquiries_trigger_ask_clarification_not_kb_reply():
    client = TestClient(care_server.app)
    vague_inputs = [
        "I need some help with something.",
        "Help me.",
        "I have a problem.",
        "Can someone assist me?",
        "Something is wrong with my order.",
        "Something is wrong with my order ORD-1008.",
    ]

    for msg in vague_inputs:
        parsed = parse_user_input(msg)
        assert parsed["issue_type"] == "ask_clarification", f"Expected ask_clarification for {msg!r}, got {parsed}"
        assert parsed["is_ambiguous"] is True
        assert parsed["is_policy_question"] is False
        assert parsed["confidence"] <= 0.45

        for email in ("henry.marsh@email.com", "bob.mendes@email.com"):
            if "ORD-1008" in msg and email == "bob.mendes@email.com":
                # Cross-customer protection: Bob cannot inspect Henry's ORD-1008
                unauth = client.post("/process", json={"input": msg, "email": email})
                assert unauth.status_code == 403
                continue
            resp = client.post("/process", json={"input": msg, "email": email})
            assert resp.status_code == 200
            body = resp.json()
            assert body["decision_type"] == "ask_clarification", f"Failed on ({msg!r}, {email}): {body}"
            assert body["policy_applied"] == "standard_policy"
            assert body["result_state"] == "needs_info"
            assert body["action_status"] == "pending"
            assert body["confidence"] <= 0.45
            assert "knowledge_base_inquiry" != body["policy_applied"]
            assert "please" in body["reason"].lower() or "details" in body["reason"].lower()


def test_genuine_general_policy_questions_still_get_kb_reply():
    client = TestClient(care_server.app)
    policy_questions = [
        "What is your return policy?",
        "Do you offer exchanges?",
        "How do returns work?",
        "What is your warranty policy?",
        "How long is the return window?",
    ]

    for q in policy_questions:
        parsed = parse_user_input(q)
        assert parsed["issue_type"] == "inquiry", f"Failed on FAQ {q!r}: {parsed}"
        assert parsed["is_policy_question"] is True
        assert parsed["is_ambiguous"] is False

        resp = client.post("/process", json={"input": q, "email": "henry.marsh@email.com"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["decision_type"] == "reply"
        assert body["policy_applied"] == "knowledge_base_inquiry"
        assert body["result_state"] == "completed"
        assert "complete data" not in (body.get("confidence_reason") or "").lower()


def test_anna_adapter_vague_inquiry_asks_clarification():
    resp = process_care_support(
        {
            "message": "I need some help with something.",
            "customer_email": "henry.marsh@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    assert data["decision"] == "ask_clarification"
    assert data["action_status"] == "pending"
    assert data["confidence"] <= 0.45
    assert "details" in data["customer_message"].lower()


# ─── Task 2: Confidence Calibration ──────────────────────────────────────────


def test_confidence_calibration_across_completeness_levels():
    client = TestClient(care_server.app)

    # 1. Empty string input parser
    empty_parsed = parse_user_input("   ")
    assert empty_parsed["issue_type"] == "ask_clarification"
    assert empty_parsed["confidence"] == 0.0
    empty_calc = ConfidenceCalculator.calculate_breakdown(empty_parsed, {}, None, None, False)
    assert empty_calc["confidence"] == 0.0

    # 2. Insufficient customer info (missing identity / unknown customer)
    missing_cust = client.post("/process", json={"input": "I need some help with something."})
    assert missing_cust.status_code == 200
    assert missing_cust.json()["policy_applied"] == "identity_validation"
    assert missing_cust.json()["confidence"] <= 0.40

    unknown_cust = client.post(
        "/process",
        json={"input": "Check my order", "email": "nobody@example.com"},
    )
    assert unknown_cust.status_code == 200
    assert unknown_cust.json()["status"] == "customer_not_found"
    assert unknown_cust.json()["confidence"] <= 0.40

    # 3. Missing / unknown / multiple order identifiers must NEVER report high confidence
    missing_ord = client.post(
        "/process",
        json={"input": "Check ORD-9999.", "email": "henry.marsh@email.com"},
    )
    assert missing_ord.status_code == 200
    mo_body = missing_ord.json()
    assert mo_body["decision_type"] == "ask"
    assert mo_body["status"] == "order_not_found"
    assert mo_body["confidence"] <= 0.45

    multi_ord = client.post(
        "/process",
        json={"input": "What is the current status of my order?", "email": "henry.marsh@email.com"},
    )
    assert multi_ord.status_code == 200
    assert multi_ord.json()["decision_type"] == "ask"
    assert multi_ord.json()["confidence"] <= 0.45

    # 4. Conflicting / ambiguous intent
    conflict = client.post(
        "/process",
        json={"input": "Should I cancel ORD-1014 or return it? Can't decide.", "email": "henry.marsh@email.com"},
    )
    assert conflict.status_code == 200
    assert conflict.json()["decision_type"] == "ask_clarification"
    assert conflict.json()["confidence"] <= 0.45

    # 5. Explicitly identified valid order-status query keeps high confidence
    explicit_status = client.post(
        "/process",
        json={"input": "What is the current status of my order ORD-1008?", "email": "henry.marsh@email.com"},
    )
    assert explicit_status.status_code == 200
    es_body = explicit_status.json()
    assert es_body["decision_type"] == "reply"
    assert es_body["policy_applied"] == "order_status_check"
    assert es_body["confidence"] == 0.90
    assert es_body["confidence_breakdown"]["data_completeness"] == 1.0

    # 6. Single-order inferred status query stays healthy read-only reply (>= 0.80)
    inferred_status = client.post(
        "/process",
        json={"input": "Is my order still processing?", "email": "frank.osei@email.com"},
    )
    assert inferred_status.status_code == 200
    is_body = inferred_status.json()
    assert is_body["decision_type"] == "reply"
    assert is_body["policy_applied"] == "order_status_check"
    assert is_body["confidence"] >= 0.80


# ─── Task 4: Strict HTTP 403 Security Verification ───────────────────────────


def test_authenticated_cross_customer_order_access_returns_403_without_leaks():
    client = TestClient(care_server.app)

    # Confirm unauthenticated request asks for identity (NOT mistaken for HTTP 403)
    unauth_identity = client.post("/process", json={"input": "What is the status of ORD-1001?"})
    assert unauth_identity.status_code == 200
    assert unauth_identity.json()["policy_applied"] == "identity_validation"

    # Now verify every authenticated cross-customer vector enforces HTTP 403
    attack_payloads = [
        {"input": "What is the status of ORD-1001?", "email": "henry.marsh@email.com"},
        {"input": "Check my order status", "email": "henry.marsh@email.com", "order_id": "ORD-1001"},
        {"input": "Check my order status", "email": "henry.marsh@email.com", "order_id": "ord-1001"},
        {"input": "My item on ORD-1001 arrived damaged", "customer_id": "C008"},
        {"input": "Cancel order ORD-1001 immediately", "email": "henry.marsh@email.com"},
    ]
    sensitive_fragments = ("alice", "turner", "c001", "p001", "headphones", "129.99", "2024-02-14", "delivered")

    for payload in attack_payloads:
        resp = client.post("/process", json=payload)
        assert resp.status_code == 403, f"Expected HTTP 403 for {payload}, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body["status"] == "access_denied"
        assert body["result_state"] == "error"
        assert body["decision_type"] == "reject"
        assert body["policy_applied"] == "order_ownership_validation"
        raw_lower = resp.text.lower()
        for fragment in sensitive_fragments:
            assert fragment not in raw_lower, f"Sensitive owner/order fragment {fragment!r} leaked in: {resp.text}"
