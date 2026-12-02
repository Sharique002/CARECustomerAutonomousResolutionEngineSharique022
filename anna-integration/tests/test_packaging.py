"""Standalone wheel build, installation, and isolation tests for CARE x Anna."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from care_support.errors import ERR_CARE_UNAVAILABLE


def _clean_env(isolated_env: dict[str, str], care_root: Path) -> dict[str, str]:
    env = dict(isolated_env)
    env.pop("CARE_PROJECT_ROOT", None)
    env.pop("CARE_DATA_DIR", None)
    env.pop("CARE_LOG_DIR", None)
    env.pop("PYTHONPATH", None)
    # Strip repo root from PATH if not needed, keep uv reachable
    return env


def test_wheel_excludes_customer_data_and_runs_isolated_outside_repo(
    care_root: Path,
    executa_dir: Path,
    isolated_env: dict[str, str],
):
    dist_base = care_root / ".tools" / "tmp"
    dist_base.mkdir(parents=True, exist_ok=True)
    outside_base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())

    with (
        tempfile.TemporaryDirectory(dir=dist_base) as build_tmp,
        tempfile.TemporaryDirectory(dir=outside_base) as ext_tmp,
    ):
        build_dir = Path(build_tmp)
        ext_root = Path(ext_tmp)
        assert not str(ext_root.resolve()).lower().startswith(str(care_root.resolve()).lower())

        uv_bin = shutil.which("uv", path=isolated_env["PATH"]) or "uv"

        # Build shared care-engine wheel + tool-dev-care-support wheel
        b1 = subprocess.run(
            [uv_bin, "build", "--project", str(care_root), "--wheel", "--out-dir", str(build_dir)],
            capture_output=True,
            text=True,
            env=isolated_env,
            timeout=60,
        )
        assert b1.returncode == 0, b1.stderr

        b2 = subprocess.run(
            [uv_bin, "build", "--project", str(executa_dir), "--wheel", "--out-dir", str(build_dir)],
            capture_output=True,
            text=True,
            env=isolated_env,
            timeout=60,
        )
        assert b2.returncode == 0, b2.stderr

        care_whl = next(build_dir.glob("care_engine-*.whl"))
        exec_whl = next(build_dir.glob("tool_dev_care_support-*.whl"))

        # Verify no customer PII / data files were bundled inside either wheel
        for whl in (care_whl, exec_whl):
            with zipfile.ZipFile(whl) as zf:
                names = zf.namelist()
            assert not any("customers.json" in n or "orders.json" in n or "tickets.json" in n for n in names), names

        # 1) Dependency-check venv: install ONLY tool-dev-care-support --no-deps to verify meaningful error
        missing_dep_venv = ext_root / "venv_missing_dep"
        subprocess.run([uv_bin, "venv", str(missing_dep_venv), "--python", "3.11"], check=True, env=isolated_env)
        subprocess.run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(missing_dep_venv / "Scripts" / "python.exe"),
                "--no-deps",
                str(exec_whl),
            ],
            check=True,
            env=isolated_env,
        )
        missing_exe = missing_dep_venv / "Scripts" / "tool-dev-care-support.exe"
        no_dep_env = _clean_env(isolated_env, care_root)
        p_miss = subprocess.Popen(
            [str(missing_exe)],
            cwd=str(ext_root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=no_dep_env,
        )
        reqs_miss = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "health"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "invoke",
                        "params": {"tool": "care_support", "arguments": {"message": "Need refund"}},
                    }
                ),
            ]
        ) + "\n"
        out_miss, err_miss = p_miss.communicate(input=reqs_miss.encode("utf-8"), timeout=20)
        assert p_miss.returncode == 0, err_miss.decode()
        miss_frames = [json.loads(line) for line in out_miss.decode("utf-8").splitlines() if line.strip()]
        assert miss_frames[0]["result"]["status"] == "error"
        assert miss_frames[0]["result"]["details"]["imports_ok"] is False
        assert "care-engine" in miss_frames[0]["result"]["message"].lower()
        assert miss_frames[1]["result"]["success"] is False
        assert miss_frames[1]["result"]["data"]["error_code"] == ERR_CARE_UNAVAILABLE

        # 2) Complete isolated venv: install both wheels, run OUTSIDE CARE repo
        iso_venv = ext_root / "venv_full"
        subprocess.run([uv_bin, "venv", str(iso_venv), "--python", "3.11"], check=True, env=isolated_env)
        subprocess.run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(iso_venv / "Scripts" / "python.exe"),
                "--find-links",
                str(build_dir),
                str(exec_whl),
            ],
            check=True,
            env=isolated_env,
        )
        iso_exe = iso_venv / "Scripts" / "tool-dev-care-support.exe"
        iso_py = iso_venv / "Scripts" / "python.exe"

        # 2a) Verify imports work cleanly even with zero data configured
        imp_proc = subprocess.run(
            [str(iso_py), "-c", "import care_support, decision_engine, agent.brain, tools.customer; print('IMPORTS_OK')"],
            cwd=str(ext_root),
            env=no_dep_env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert imp_proc.returncode == 0 and "IMPORTS_OK" in imp_proc.stdout, imp_proc.stderr

        # 2b) Without CARE_DATA_DIR outside repo -> explicit data config error, no hidden repo fallback
        p_nodata = subprocess.Popen(
            [str(iso_exe)],
            cwd=str(ext_root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=no_dep_env,
        )
        out_nd, _ = p_nodata.communicate(
            input=(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "health"}) + "\n").encode("utf-8"),
            timeout=20,
        )
        nd_frame = json.loads(out_nd.decode("utf-8").splitlines()[0])["result"]
        assert nd_frame["status"] == "error"
        assert nd_frame["details"]["imports_ok"] is True
        assert nd_frame["details"]["data_dir_configured"] is False
        assert "CARE_DATA_DIR" in nd_frame["message"]

        # 2c) With external synthetic CARE_DATA_DIR + CARE_LOG_DIR -> health ready + valid invoke works
        ext_data = ext_root / "synthetic_data"
        ext_logs = ext_root / "synthetic_logs"
        ext_data.mkdir()
        (ext_data / "customers.json").write_text(
            json.dumps(
                [
                    {
                        "customer_id": "SYN-1",
                        "name": "Synthetic Tester",
                        "email": "syn.tester@example.org",
                        "tier": "standard",
                        "notes": "Isolated synthetic test account.",
                    }
                ]
            ),
            encoding="utf-8",
        )
        (ext_data / "orders.json").write_text(
            json.dumps(
                [
                    {
                        "order_id": "ORD-9001",
                        "customer_id": "SYN-1",
                        "product_id": "SYN-P1",
                        "amount": 99.50,
                        "status": "processing",
                        "order_date": "2026-01-10",
                        "return_deadline": None,
                        "refund_status": None,
                    }
                ]
            ),
            encoding="utf-8",
        )
        (ext_data / "products.json").write_text(
            json.dumps(
                [
                    {
                        "id": "SYN-P1",
                        "product_id": "SYN-P1",
                        "name": "Synthetic Lamp",
                        "returnable": True,
                        "return_window_days": 30,
                        "warranty_months": 12,
                    }
                ]
            ),
            encoding="utf-8",
        )
        (ext_data / "knowledge-base.md").write_text("# Synthetic KB\nProcessing orders may be cancelled.", encoding="utf-8")

        ready_env = dict(no_dep_env)
        ready_env["CARE_DATA_DIR"] = str(ext_data)
        ready_env["CARE_LOG_DIR"] = str(ext_logs)

        p_ok = subprocess.Popen(
            [str(iso_exe)],
            cwd=str(ext_root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ready_env,
        )
        reqs_ok = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "health"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "invoke",
                        "params": {
                            "tool": "care_support",
                            "arguments": {
                                "message": "Please cancel my order ORD-9001",
                                "customer_email": "syn.tester@example.org",
                            },
                        },
                    }
                ),
            ]
        ) + "\n"
        out_ok, err_ok = p_ok.communicate(input=reqs_ok.encode("utf-8"), timeout=20)
        assert p_ok.returncode == 0, err_ok.decode()
        ok_frames = [json.loads(line) for line in out_ok.decode("utf-8").splitlines() if line.strip()]
        assert ok_frames[0]["result"]["status"] == "ready"
        assert ok_frames[0]["result"]["details"]["data_source"] == "env:CARE_DATA_DIR"
        assert ok_frames[1]["result"]["success"] is True
        inv_data = ok_frames[1]["result"]["data"]
        assert inv_data["decision"] == "cancel"
        assert inv_data["action_status"] == "simulated"
        assert inv_data["order_context"]["order_id"] == "ORD-9001"
        assert (ext_logs / "audit_log.jsonl").is_file()
