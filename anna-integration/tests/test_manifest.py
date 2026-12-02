"""Manifest, schema, and Anna configuration consistency tests."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from care_support.manifest import KNOWN_LIMITATIONS, MANIFEST, TOOL_CAPABILITIES, TOOL_ID


def test_executa_manifest_required_fields():
    assert MANIFEST["name"] == TOOL_ID == "tool-dev-care-support"
    assert MANIFEST["display_name"]
    assert MANIFEST["version"] == "1.0.0"
    assert MANIFEST["description"]
    assert isinstance(MANIFEST["tools"], list)
    assert len(MANIFEST["tools"]) == 1

    tool = MANIFEST["tools"][0]
    assert tool["name"] == "care_support"
    assert isinstance(tool["description"], str) and len(tool["description"]) > 40
    assert "simulated" in tool["description"].lower()

    params = {p["name"]: p for p in tool["parameters"]}
    assert set(params.keys()) == {"message", "customer_email", "customer_id", "order_id"}
    assert params["message"]["required"] is True
    assert params["message"]["type"] == "string"
    for opt in ("customer_email", "customer_id", "order_id"):
        assert params[opt]["required"] is False
        assert params[opt]["type"] == "string"


def test_manifest_does_not_advertise_unimplemented_capabilities():
    desc_lower = (MANIFEST["description"] + " " + MANIFEST["tools"][0]["description"]).lower()
    assert "simulated" in desc_lower
    assert "real-time credit card" not in desc_lower
    assert TOOL_CAPABILITIES
    assert any("simulated" in item.lower() for item in KNOWN_LIMITATIONS)


def test_executa_json_and_pyproject_align_with_manifest(executa_dir: Path, integration_root: Path):
    executa_json = json.loads((executa_dir / "executa.json").read_text("utf-8"))
    assert executa_json["tool_id"] == TOOL_ID
    assert executa_json["type"] == "python"
    assert executa_json["executa_type"] == "tool"
    assert executa_json["version"] == MANIFEST["version"]

    pyproject = tomllib.loads((executa_dir / "pyproject.toml").read_text("utf-8"))
    assert pyproject["project"]["name"] == TOOL_ID
    assert TOOL_ID in pyproject["project"]["scripts"]

    app_manifest = json.loads((integration_root / "manifest.json").read_text("utf-8"))
    assert app_manifest["schema"] == 4
    req_ids = [item["tool_id"] for item in app_manifest["required_executas"]]
    assert req_ids == [TOOL_ID]

    app_meta = json.loads((integration_root / "app.json").read_text("utf-8"))
    assert app_meta["name"]
    assert app_meta["description"]
