"""Integration tests verifying care_support reuses real CARE logic end-to-end."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from care_support.adapter import process_care_support


def test_refund_warranty_escalation_headphones_alice():
    resp = process_care_support(
        {
            "message": "My headphones stopped working. I purchased them recently. Can I get a refund?",
            "customer_email": "alice.turner@email.com",
        }
    )
    assert resp["success"] is True
    assert resp["error"] is None
    data = resp["data"]
    assert data["decision"] == "escalate"
    assert data["policy_applied"] == "warranty_escalation_policy"
    assert data["confidence"] == 0.88
    assert data["requires_escalation"] is True
    assert data["action_status"] == "recommended"
    assert data["simulated"] is True
    assert data["order_context"]["order_id"] == "ORD-1001"


def test_damaged_item_refund_simulated():
    resp = process_care_support(
        {
            "message": "My order ORD-1008 arrived damaged with a cracked base",
            "customer_email": "henry.marsh@email.com",
        }
    )
    assert resp["success"] is True
    data = resp["data"]
    assert data["decision"] == "refund"
    assert data["policy_applied"] == "damaged_item_policy"
    assert data["confidence"] == 0.95
    assert data["requires_escalation"] is False
    assert data["action_status"] == "simulated"
    assert data["simulated"] is True
    assert data["actions"][0]["amount"] == 44.99


def test_cancellation_processing_order_vs_shipped_order():
    cancel_ok = process_care_support(
        {
            "message": "I want to cancel my order right away",
            "customer_email": "frank.osei@email.com",
        }
    )
    assert cancel_ok["success"] is True
    assert cancel_ok["data"]["decision"] == "cancel"
    assert cancel_ok["data"]["action_status"] == "simulated"
    assert cancel_ok["data"]["simulated"] is True

    cancel_shipped = process_care_support(
        {
            "message": "Please cancel my order before shipping",
            "customer_email": "james.wu@email.com",
        }
    )
    assert cancel_shipped["success"] is True
    assert cancel_shipped["data"]["decision"] == "reject"
    assert cancel_shipped["data"]["policy_applied"] == "return_policy"
    assert cancel_shipped["data"]["action_status"] == "simulated"


def test_change_of_mind_expired_and_vip_override():
    standard_expired = process_care_support(
        {
            "message": "I changed my mind and don't like my smart watch. Can I return it?",
            "customer_email": "bob.mendes@email.com",
        }
    )
    assert standard_expired["success"] is True
    assert standard_expired["data"]["decision"] == "reject"
    assert standard_expired["data"]["confidence"] == 0.88

    vip_override = process_care_support(
        {
            "message": "I'd like to return order ORD-1005, changed my mind.",
            "customer_email": "emma.collins@email.com",
        }
    )
    assert vip_override["success"] is True
    assert vip_override["data"]["decision"] == "refund"
    assert vip_override["data"]["policy_applied"] == "vip_override_policy"
    assert vip_override["data"]["action_status"] == "simulated"


def test_customer_id_resolution_and_missing_order_fallback():
    by_id = process_care_support(
        {
            "message": "Can you confirm my refund went through?",
            "customer_id": "C009",
        }
    )
    assert by_id["success"] is True
    assert by_id["data"]["decision"] == "reply"
    assert by_id["data"]["action_status"] == "drafted"

    # Customer asks about a product they never purchased -> no unrelated order substitution
    missing_order = process_care_support(
        {
            "message": "My smart watch stopped working, I want a refund",
            "customer_email": "frank.osei@email.com",
        }
    )
    assert missing_order["success"] is True
    assert missing_order["data"]["decision"] == "ask"
    assert missing_order["data"]["policy_applied"] == "order_validation"
    assert missing_order["data"]["order_context"] is None


def test_low_confidence_ambiguous_request_asks_clarification():
    resp = process_care_support(
        {
            "message": "hey i need help with the thing i got",
            "customer_email": "james.wu@email.com",
        }
    )
    assert resp["success"] is True
    assert resp["data"]["decision"] in ("ask", "ask_clarification")
    assert resp["data"]["action_status"] == "pending"


def test_missing_product_safe_fallback(tmp_path: Path, care_root: Path, integration_root: Path):
    import subprocess
    import sys

    # Create an isolated CARE copy where ORD-1006 points to a non-existent product ID
    fake_care = tmp_path / "care_copy"
    for folder in ("agent", "tools", "utils", "data"):
        shutil.copytree(care_root / folder, fake_care / folder)
    shutil.copy2(care_root / "decision_engine.py", fake_care / "decision_engine.py")

    orders_file = fake_care / "data" / "orders.json"
    orders = json.loads(orders_file.read_text("utf-8"))
    for o in orders:
        if o["order_id"] == "ORD-1006":
            o["product_id"] = "P999_MISSING"
    orders_file.write_text(json.dumps(orders), encoding="utf-8")

    env = {"CARE_PROJECT_ROOT": str(fake_care), "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")}
    code = (
        "import json, sys; "
        f"sys.path.insert(0, r'{integration_root / 'executas'}'); "
        "from care_support.adapter import process_care_support; "
        "print(json.dumps(process_care_support({'message':'I want a refund for order ORD-1006','customer_email':'frank.osei@email.com'})))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=15)
    assert proc.returncode == 0, proc.stderr
    resp = json.loads(proc.stdout.strip().splitlines()[-1])
    assert resp["success"] is True
    assert resp["data"]["decision"] == "ask_clarification"
    assert resp["data"]["policy_applied"] == "product_validation"
    assert resp["data"]["requires_escalation"] is True
