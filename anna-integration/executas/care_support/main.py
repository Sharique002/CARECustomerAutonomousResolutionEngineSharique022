#!/usr/bin/env python3
"""Anna Python Executa stdio JSON-RPC 2.0 server for CARE."""

from __future__ import annotations

import json
import signal
import sys
from pathlib import Path
from typing import Any, Dict, Optional, TextIO


# Ensure package import works both via `tool-dev-care-support` script and direct execution
if __package__ in (None, ""):
    _EXECUTAS_DIR = str(Path(__file__).resolve().parent.parent)
    if _EXECUTAS_DIR not in sys.path:
        sys.path.insert(0, _EXECUTAS_DIR)

from care_support.adapter import check_readiness, process_care_support  # noqa: E402
from care_support.errors import (  # noqa: E402
    JSONRPC_INTERNAL_ERROR,
    JSONRPC_INVALID_PARAMS,
    JSONRPC_INVALID_REQUEST,
    JSONRPC_METHOD_NOT_FOUND,
    JSONRPC_PARSE_ERROR,
    JsonRpcProtocolError,
)
from care_support.manifest import MANIFEST, PLUGIN_VERSION  # noqa: E402


PROTOCOL_VERSION = "2.0"


def _configure_stdio() -> TextIO:
    """
    Configure UTF-8 LF-only stdio streams and isolate protocol stdout from diagnostics.

    Captures the original stdout handle for JSON-RPC frames and redirects sys.stdout
    to sys.stderr so any stray print() in CARE or dependencies cannot corrupt framing.
    """
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    proto_out = sys.stdout
    if hasattr(proto_out, "reconfigure"):
        proto_out.reconfigure(encoding="utf-8", newline="\n")

    sys.stdout = sys.stderr
    return proto_out


def _write_frame(out_stream: TextIO, payload: Dict[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    out_stream.write(line + "\n")
    out_stream.flush()


def handle_rpc_request(
    request: Any,
    *,
    care_root_override: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """
    Process a single parsed JSON-RPC 2.0 request object.

    Returns a response dict, or None for valid JSON-RPC 2.0 notifications (requests
    without an 'id' member).
    """
    if not isinstance(request, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": JSONRPC_INVALID_REQUEST, "message": "Request must be a JSON object."},
        }

    has_id = "id" in request
    req_id = request.get("id")

    if request.get("jsonrpc") != "2.0":
        if not has_id:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id if isinstance(req_id, (str, int)) or req_id is None else None,
            "error": {"code": JSONRPC_INVALID_REQUEST, "message": "Field 'jsonrpc' must equal '2.0'."},
        }

    if has_id and not (req_id is None or isinstance(req_id, (str, int))) or isinstance(req_id, bool):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": JSONRPC_INVALID_REQUEST, "message": "Field 'id' must be string, integer, or null."},
        }

    method = request.get("method")
    if not isinstance(method, str) or not method:
        if not has_id:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": JSONRPC_INVALID_REQUEST, "message": "Field 'method' must be a non-empty string."},
        }

    params = request.get("params")
    if params is not None and not isinstance(params, dict):
        if not has_id:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": JSONRPC_INVALID_PARAMS, "message": "Field 'params' must be a JSON object."},
        }
    params = params or {}

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion")
            if client_proto is not None and not isinstance(client_proto, str):
                raise JsonRpcProtocolError(JSONRPC_INVALID_PARAMS, "protocolVersion must be a string.")
            result: Any = {
                "protocolVersion": PROTOCOL_VERSION,
                "server_info": {
                    "name": MANIFEST["name"],
                    "version": PLUGIN_VERSION,
                },
                "capabilities": {},
            }
        elif method == "describe":
            result = MANIFEST
        elif method == "health":
            readiness = check_readiness(care_root_override)
            result = {
                "status": readiness["status"],
                "message": readiness["message"],
                "details": readiness["details"],
            }
        elif method == "invoke":
            tool_name = params.get("tool")
            if not isinstance(tool_name, str) or not tool_name:
                raise JsonRpcProtocolError(JSONRPC_INVALID_PARAMS, "invoke requires non-empty string params.tool.")
            if tool_name != "care_support":
                raise JsonRpcProtocolError(JSONRPC_METHOD_NOT_FOUND, f"Unknown tool: {tool_name}")

            raw_args = params.get("arguments")
            if raw_args is None:
                raw_args = {}
            elif not isinstance(raw_args, dict):
                raise JsonRpcProtocolError(JSONRPC_INVALID_PARAMS, "params.arguments must be a JSON object.")

            raw_context = params.get("context")
            if raw_context is not None and not isinstance(raw_context, dict):
                raise JsonRpcProtocolError(JSONRPC_INVALID_PARAMS, "params.context must be a JSON object.")

            result = process_care_support(
                raw_args,
                raw_context,
                care_root_override=care_root_override,
            )
        else:
            raise JsonRpcProtocolError(JSONRPC_METHOD_NOT_FOUND, f"Unknown method: {method}")

        if not has_id:
            return None

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": result,
        }

    except JsonRpcProtocolError as exc:
        if not has_id:
            return None
        err_obj: Dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.data is not None:
            err_obj["data"] = exc.data
        return {"jsonrpc": "2.0", "id": req_id, "error": err_obj}

    except Exception as exc:
        print(f"[care_support] Unhandled RPC exception: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        if not has_id:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": JSONRPC_INTERNAL_ERROR, "message": "Internal Executa error."},
        }


def run_stdio_loop(
    in_stream: TextIO,
    out_stream: TextIO,
    *,
    care_root_override: Optional[Path] = None,
) -> int:
    """Long-running JSON-RPC 2.0 line loop until stdin EOF."""
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue

        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _write_frame(
                out_stream,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": JSONRPC_PARSE_ERROR, "message": f"Parse error: {exc.msg}"},
                },
            )
            continue

        resp = handle_rpc_request(req, care_root_override=care_root_override)
        if resp is not None:
            _write_frame(out_stream, resp)

    return 0


def main() -> None:
    proto_out = _configure_stdio()

    def _handle_signal(signum: int, _frame: Any) -> None:
        print(f"[care_support] Received signal {signum}; shutting down cleanly.", file=sys.stderr, flush=True)
        try:
            proto_out.flush()
            sys.stderr.flush()
        finally:
            raise SystemExit(0)

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle_signal)
            except (ValueError, OSError):
                pass

    try:
        code = run_stdio_loop(sys.stdin, proto_out)
    except BrokenPipeError:
        code = 0
    finally:
        try:
            proto_out.flush()
            sys.stderr.flush()
        except Exception:
            pass

    raise SystemExit(code)


if __name__ == "__main__":
    main()
