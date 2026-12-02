"""Runtime dataset and log directory resolution for CARE core and packaged distributions."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Optional, Tuple


def _is_packaged_location(path: Path) -> bool:
    parts = {part.lower() for part in path.parts}
    return "site-packages" in parts or "dist-packages" in parts


def resolve_data_dir_with_source(override: Optional[Path] = None) -> Tuple[Optional[Path], Optional[str]]:
    """
    Resolve the CARE dataset directory and identify its configuration source.

    Resolution order:
    1. Explicit `override` path (`override` itself if it looks like a data dir, else `override / "data"`).
    2. `CARE_DATA_DIR` environment variable (strict: no fallback if invalid).
    3. `CARE_PROJECT_ROOT` environment variable -> `<root>/data` (strict: no fallback if invalid).
    4. Source checkout `<repo>/data` when running directly from a local repository checkout.
    5. `<cwd>/data` when present in the current working directory.
    """
    if override is not None:
        cand = Path(override)
        if cand.is_dir() and (cand / "customers.json").is_file():
            return cand, "override"
        sub = cand / "data"
        if sub.is_dir():
            return sub, "override"
        return None, "override"

    env_data = os.environ.get("CARE_DATA_DIR", "").strip()
    if env_data:
        cand = Path(env_data)
        return (cand, "env:CARE_DATA_DIR") if cand.is_dir() else (None, "env:CARE_DATA_DIR")

    env_root = os.environ.get("CARE_PROJECT_ROOT", "").strip()
    if env_root:
        cand = Path(env_root) / "data"
        return (cand, "env:CARE_PROJECT_ROOT") if cand.is_dir() else (None, "env:CARE_PROJECT_ROOT")

    here = Path(__file__).resolve()
    pkg_parent = here.parent.parent
    if not _is_packaged_location(here) and (pkg_parent / "decision_engine.py").is_file():
        local_data = pkg_parent / "data"
        if local_data.is_dir():
            return local_data, "workspace"

    cwd_data = Path.cwd().resolve() / "data"
    if cwd_data.is_dir():
        return cwd_data, "cwd"

    return None, None


def resolve_data_dir(override: Optional[Path] = None) -> Optional[Path]:
    """Return resolved CARE dataset directory, or None when not configured/available."""
    data_dir, _ = resolve_data_dir_with_source(override)
    return data_dir


def resolve_data_file(filename: str, override: Optional[Path] = None) -> Optional[Path]:
    """Resolve a specific file inside the configured CARE data directory."""
    data_dir = resolve_data_dir(override)
    if data_dir is None:
        return None
    target = data_dir / filename
    return target if target.is_file() else None


def load_json_dataset(
    filename: str,
    *,
    required: bool = False,
    override: Optional[Path] = None,
) -> list[Any]:
    """Load a list-shaped JSON dataset cleanly without crashing module imports."""
    target = resolve_data_file(filename, override=override)
    if target is None:
        if required:
            raise FileNotFoundError(
                f"CARE dataset file '{filename}' could not be located. "
                "Set CARE_DATA_DIR or CARE_PROJECT_ROOT to a directory containing CARE data files."
            )
        return []

    try:
        with open(target, "r", encoding="utf-8") as handle:
            parsed = json.load(handle)
    except Exception:
        if required:
            raise
        return []

    if not isinstance(parsed, list):
        if required:
            raise ValueError(f"CARE dataset '{target}' must contain a JSON array.")
        return []

    return parsed


def resolve_logs_dir() -> Path:
    """Resolve a writable directory for CARE JSONL and failure logs."""
    env_logs = os.environ.get("CARE_LOG_DIR", "").strip()
    if env_logs:
        path = Path(env_logs)
        path.mkdir(parents=True, exist_ok=True)
        return path

    env_root = os.environ.get("CARE_PROJECT_ROOT", "").strip()
    if env_root:
        path = Path(env_root) / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    here = Path(__file__).resolve()
    pkg_parent = here.parent.parent
    if not _is_packaged_location(here) and (pkg_parent / "decision_engine.py").is_file():
        path = pkg_parent / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    cwd_logs = Path.cwd().resolve() / "logs"
    try:
        cwd_logs.mkdir(parents=True, exist_ok=True)
        return cwd_logs
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "care-agent-logs"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback
