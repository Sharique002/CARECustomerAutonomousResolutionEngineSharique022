"""Error handling, validation, and readiness failure tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from care_support.adapter import check_readiness, process_care_support
from care_support.errors import (
    ERR_ACTION_FAILED,
    ERR_CARE_UNAVAILABLE,
    ERR_INVALID_IDENTITY,
    ERR_ORDER_NOT_FOUND,
    ERR_UNKNOWN_CUSTOMER,
    ERR_VALIDATION,
)


def test_empty_and_invalid_message_rejected():
    for bad in ("", "   \n\t ", None, 123):
        resp = process_care_support({"message": bad, "customer_email": "alice.turner@email.com"})
        assert resp["success"] is False
        assert resp["data"]["error_code"] == ERR_VALIDATION


def test_unknown_arguments_rejected():
    resp = process_care_support(
        {
            "message": "Help with headphones",
            "customer_email": "alice.turner@email.com",
            "unexpected": "value",
        }
    )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_VALIDATION


def test_invalid_and_conflicting_identities():
    bad_email = process_care_support({"message": "Need refund", "customer_email": "not-an-email"})
    assert bad_email["success"] is False
    assert bad_email["data"]["error_code"] == ERR_INVALID_IDENTITY

    bad_cid = process_care_support({"message": "Need refund", "customer_id": "C001; DROP TABLE"})
    assert bad_cid["success"] is False
    assert bad_cid["data"]["error_code"] == ERR_INVALID_IDENTITY

    conflict = process_care_support(
        {
            "message": "Need refund",
            "customer_email": "alice.turner@email.com",
            "customer_id": "C002",
        }
    )
    assert conflict["success"] is False
    assert conflict["data"]["error_code"] == ERR_INVALID_IDENTITY


def test_unknown_customer_email_and_id_fail_safely():
    unknown_email = process_care_support(
        {"message": "My headphones stopped working", "customer_email": "nobody@example.com"}
    )
    assert unknown_email["success"] is False
    assert unknown_email["data"]["error_code"] == ERR_UNKNOWN_CUSTOMER

    unknown_id = process_care_support(
        {"message": "My headphones stopped working", "customer_id": "C999"}
    )
    assert unknown_id["success"] is False
    assert unknown_id["data"]["error_code"] == ERR_UNKNOWN_CUSTOMER


def test_missing_explicit_order_id():
    resp = process_care_support(
        {
            "message": "Refund for order ORD-9999",
            "customer_email": "david.park@email.com",
        }
    )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_ORDER_NOT_FOUND


def test_care_import_and_data_readiness_failure(tmp_path: Path, executa_command, isolated_env):
    import json
    import subprocess

    empty_root = tmp_path / "missing_care"
    empty_root.mkdir()

    readiness = check_readiness(care_root_override=empty_root)
    assert readiness["ready"] is False
    assert readiness["status"] == "error"
    assert readiness["details"]["process"] == "alive"
    assert readiness["details"]["care_root_found"] is False

    resp = process_care_support(
        {"message": "Need help", "customer_email": "alice.turner@email.com"},
        care_root_override=empty_root,
    )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_CARE_UNAVAILABLE

    # Also verify via live subprocess with CARE_PROJECT_ROOT pointing to empty_root
    bad_env = dict(isolated_env)
    bad_env["CARE_PROJECT_ROOT"] = str(empty_root)
    reqs = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "health"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "invoke", "params": {"tool": "care_support", "arguments": {"message": "Need help", "customer_email": "alice.turner@email.com"}}}),
    ]) + "\n"
    proc = subprocess.run(executa_command, input=reqs.encode("utf-8"), capture_output=True, env=bad_env, cwd=str(tmp_path), timeout=15)
    assert proc.returncode == 0
    lines = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
    assert len(lines) == 2
    assert lines[0]["result"]["status"] == "error"
    assert lines[0]["result"]["details"]["process"] == "alive"
    assert lines[1]["result"]["success"] is False
    assert lines[1]["result"]["data"]["error_code"] == ERR_CARE_UNAVAILABLE


def test_failed_action_never_reports_success():
    with patch("agent.brain.execute_action", return_value={"success": False, "status": "failed", "reason": "Simulated gateway failure"}):
        resp = process_care_support(
            {
                "message": "My order ORD-1008 arrived damaged",
                "customer_email": "henry.marsh@email.com",
            }
        )
    assert resp["success"] is False
    assert resp["data"]["error_code"] == ERR_ACTION_FAILED
    assert "gateway failure" in resp["error"].lower()
