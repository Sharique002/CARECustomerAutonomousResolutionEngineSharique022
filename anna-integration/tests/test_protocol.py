"""JSON-RPC 2.0 over stdio protocol tests using anna-executa-test and subprocess checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from anna_executa_test import assert_jsonrpc_error, assert_jsonrpc_ok, contract, executa, wire_format

from care_support.main import handle_rpc_request, run_stdio_loop


def test_anna_executa_test_uv_spawn_describe_health_and_invoke(executa_dir: Path, isolated_env, monkeypatch):
    monkeypatch.setenv("PATH", isolated_env["PATH"])
    with executa.spawn(executa_dir, extra_env=isolated_env) as client:
        init_res = client.call(
            "initialize",
            {
                "protocolVersion": "2.0",
                "clientInfo": {"name": "pytest", "version": "1.0"},
                "capabilities": {},
            },
        )
        assert init_res["protocolVersion"] == "2.0"
        assert init_res["server_info"]["name"] == "tool-dev-care-support"

        desc = client.describe()
        assert desc["name"] == "tool-dev-care-support"
        assert desc["tools"][0]["name"] == "care_support"

        health = client.health()
        assert health["status"] == "ready"
        assert health["details"]["process"] == "alive"
        assert health["details"]["care_root_found"] is True

        inv = client.invoke(
            "care_support",
            {
                "message": "My headphones stopped working. I purchased them recently. Can I get a refund?",
                "customer_email": "alice.turner@email.com",
            },
        )
        wire_format.validate_invoke_result(inv)
        assert inv["success"] is True
        assert inv["data"]["decision"] == "escalate"
        assert inv["data"]["policy_applied"] == "warranty_escalation_policy"
        assert inv["data"]["action_status"] == "recommended"
        assert inv["data"]["simulated"] is True


def test_anna_executa_contract_capture(executa_dir: Path, executa_command, isolated_env):
    c = contract.contract_for(executa_dir, command=executa_command, env=isolated_env)
    assert c.tool_id == "tool-dev-care-support"
    spec = c.tool("care_support")
    assert len(spec.parameters) == 4


def test_multiple_sequential_requests_long_running_and_stdout_isolation(executa_dir: Path, executa_command, isolated_env):
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2.0"}},
        {"jsonrpc": "2.0", "id": "req-2", "method": "describe"},
        {"jsonrpc": "2.0", "id": 3, "method": "health"},
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "invoke",
            "params": {
                "tool": "care_support",
                "arguments": {
                    "message": "Hey I just placed an order and want to cancel it",
                    "customer_email": "frank.osei@email.com",
                },
                "context": {"invoke_id": "inv-corr-4"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "invoke",
            "params": {
                "tool": "care_support",
                "arguments": {
                    "message": "Where is my order?",
                    "customer_email": "james.wu@email.com",
                },
                "context": {"invoke_id": "inv-corr-5"},
            },
        },
    ]
    stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"

    proc = subprocess.run(
        executa_command,
        input=stdin_payload.encode("utf-8"),
        capture_output=True,
        env=isolated_env,
        cwd=str(executa_dir),
        timeout=20,
    )
    assert proc.returncode == 0
    # Verify LF-only output and strictly valid JSON-RPC frames on stdout
    assert b"\r\n" not in proc.stdout
    lines = [line for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
    assert len(lines) == 5

    responses = []
    for line in lines:
        env = json.loads(line)
        wire_format.validate_response(env)
        responses.append(env)

    assert [r["id"] for r in responses] == [1, "req-2", 3, 4, 5]
    assert responses[3]["result"]["data"]["decision"] == "cancel"
    assert responses[3]["result"]["data"]["correlation_id"] == "inv-corr-4"
    assert responses[4]["result"]["data"]["decision"] == "reply"
    assert responses[4]["result"]["data"]["policy_applied"] == "shipping_status_check"
    assert responses[4]["result"]["data"]["correlation_id"] == "inv-corr-5"
    # CARE logs must be isolated to stderr, never stdout
    assert b"TICKET:" in proc.stderr or b"DECISION:" in proc.stderr


def test_malformed_json_and_protocol_errors_preserve_ids(executa_dir: Path, executa_command, isolated_env):
    raw_lines = [
        "{not valid json",
        json.dumps({"jsonrpc": "1.0", "id": 10, "method": "describe"}),
        json.dumps({"jsonrpc": "2.0", "id": 11, "method": "nonexistent_method"}),
        json.dumps({"jsonrpc": "2.0", "id": 12, "method": "invoke", "params": {"tool": "wrong_tool", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 13, "method": "invoke", "params": {"tool": "care_support", "arguments": "bad"}}),
        json.dumps({"jsonrpc": "2.0", "method": "health"}),  # notification (no id -> no response)
        json.dumps({"jsonrpc": "2.0", "id": 14, "method": "health"}),
    ]
    proc = subprocess.run(
        executa_command,
        input=("\n".join(raw_lines) + "\n").encode("utf-8"),
        capture_output=True,
        env=isolated_env,
        cwd=str(executa_dir),
        timeout=20,
    )
    assert proc.returncode == 0
    lines = [l for l in proc.stdout.decode("utf-8").splitlines() if l.strip()]
    assert len(lines) == 6
    parsed = [json.loads(l) for l in lines]
    for env in parsed:
        wire_format.validate_response(env)

    assert parsed[0]["id"] is None and parsed[0]["error"]["code"] == -32700
    assert parsed[1]["id"] == 10 and parsed[1]["error"]["code"] == -32600
    assert parsed[2]["id"] == 11 and parsed[2]["error"]["code"] == -32601
    assert parsed[3]["id"] == 12 and parsed[3]["error"]["code"] == -32601
    assert parsed[4]["id"] == 13 and parsed[4]["error"]["code"] == -32602
    assert parsed[5]["id"] == 14 and parsed[5]["result"]["status"] == "ready"
