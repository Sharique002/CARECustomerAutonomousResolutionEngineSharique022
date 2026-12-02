"""Shared pytest fixtures for CARE x Anna integration tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict

import pytest


INTEGRATION_ROOT = Path(__file__).resolve().parent.parent
EXECUTA_DIR = INTEGRATION_ROOT / "executas" / "care_support"
EXECUTAS_PARENT = INTEGRATION_ROOT / "executas"
CARE_ROOT = INTEGRATION_ROOT.parent

for p in (str(EXECUTAS_PARENT), str(CARE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture(scope="session")
def care_root() -> Path:
    return CARE_ROOT


@pytest.fixture(scope="session")
def integration_root() -> Path:
    return INTEGRATION_ROOT


@pytest.fixture(scope="session")
def executa_dir() -> Path:
    return EXECUTA_DIR


@pytest.fixture(scope="session")
def isolated_env() -> Dict[str, str]:
    """Environment dict keeping uv/temp artifacts on D: drive when available."""
    env = dict(os.environ)
    tools_dir = CARE_ROOT / ".tools"
    if tools_dir.exists():
        tmp_dir = tools_dir / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = str(tmp_dir)
        env["TMP"] = str(tmp_dir)
        env["UV_CACHE_DIR"] = str(tools_dir / "uv-cache")
        env["UV_TOOL_DIR"] = str(tools_dir / "uv-tool")
        env["UV_PYTHON_INSTALL_DIR"] = str(tools_dir / "uv-python")
    venv_scripts = CARE_ROOT / ".venv" / "Scripts"
    if venv_scripts.exists():
        env["PATH"] = f"{venv_scripts}{os.pathsep}{env.get('PATH', '')}"
    env["CARE_PROJECT_ROOT"] = str(CARE_ROOT)
    return env


@pytest.fixture(scope="session")
def executa_command() -> list[str]:
    """Direct Python module invocation for deterministic fast stdio testing."""
    return [sys.executable, "-u", str(EXECUTA_DIR / "main.py")]
