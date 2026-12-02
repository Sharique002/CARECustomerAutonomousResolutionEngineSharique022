# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Logger (Enhanced Audit)
# Description: Production-grade audit logging with structured entries
# =========================================================

import json
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO

from utils.runtime_paths import resolve_logs_dir


class Logger:
    def __init__(self, stream: Optional[TextIO] = None, quiet: bool = False):
        self.logs_dir = resolve_logs_dir()
        self.audit_file = self.logs_dir / "audit_log.jsonl"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.stream = stream
        self.quiet = quiet
        self._lock = threading.Lock()

    def _emit(self, text: str) -> None:
        if self.quiet:
            return
        target = self.stream if self.stream is not None else sys.stdout
        print(text, file=target, flush=True)

    def log(self, category: str, message: str, context: Dict[str, Any] = None) -> None:
        """Standard log entry."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": category,
            "message": message,
            "context": context or {}
        }

        self._append_to_log(entry)
        self._emit(f"[{entry['timestamp']}] {category}: {message}")

    def log_ticket_decision(
        self,
        ticket_id: str,
        customer_tier: str,
        tools_used: List[str],
        policy_applied: str,
        decision: str,
        confidence: float,
        rationale: str,
        estimated_impact: Dict[str, Any],
        escalated: bool = False,
        fraud_detected: bool = False
    ) -> None:
        """Structured audit log for ticket resolution."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": "TICKET_DECISION",
            "ticket_id": ticket_id,
            "customer_tier": customer_tier,
            "tools_used": tools_used,
            "policy_applied": policy_applied,
            "decision": decision,
            "confidence": round(confidence, 2),
            "rationale": rationale,
            "estimated_impact": estimated_impact,
            "escalated": escalated,
            "fraud_detected": fraud_detected
        }

        self._append_to_log(entry)
        self._emit(f"[{entry['timestamp']}] DECISION: {decision} (confidence={confidence:.2f}, escalated={escalated})")

    def log_tool_call(
        self,
        ticket_id: str,
        tool_name: str,
        status: str,
        result: Dict[str, Any] = None,
        error: str = None,
        retry_count: int = 0
    ) -> None:
        """Log tool execution with retry tracking."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": "TOOL_CALL",
            "ticket_id": ticket_id,
            "tool_name": tool_name,
            "status": status,
            "result": result or {},
            "error": error,
            "retry_count": retry_count
        }

        self._append_to_log(entry)
        status_str = "[+]" if status == "success" else "[-]"
        retry_str = f" (retry #{retry_count})" if retry_count > 0 else ""
        self._emit(f"[{entry['timestamp']}] {status_str} TOOL: {tool_name}{retry_str}")

    def log_reasoning(
        self,
        ticket_id: str,
        issue_type: str,
        factors: Dict[str, Any],
        decision_logic: str
    ) -> None:
        """Log reasoning process."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": "REASONING",
            "ticket_id": ticket_id,
            "issue_type": issue_type,
            "factors": factors,
            "decision_logic": decision_logic
        }

        self._append_to_log(entry)

    def log_error(
        self,
        ticket_id: str,
        component: str,
        error_message: str,
        error_type: str = "unknown"
    ) -> None:
        """Log errors with context."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": "ERROR",
            "ticket_id": ticket_id,
            "component": component,
            "error_type": error_type,
            "error_message": error_message
        }

        self._append_to_log(entry)
        self._emit(f"[{entry['timestamp']}] [-] ERROR in {component}: {error_message}")

    def create_summary_entry(
        self,
        ticket_id: str,
        processing_time_ms: int,
        status: str,
        metrics: Dict[str, Any]
    ) -> None:
        """Create summary entry for ticket processing."""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "category": "SUMMARY",
            "ticket_id": ticket_id,
            "processing_time_ms": processing_time_ms,
            "status": status,
            "metrics": metrics
        }

        self._append_to_log(entry)

    def _append_to_log(self, entry: Dict[str, Any]) -> None:
        """Safely append entry to audit log (JSONL format for performance)."""
        try:
            with self._lock:
                with open(self.audit_file, "a", encoding="utf-8") as f:
                    json.dump(entry, f)
                    f.write("\n")
        except Exception as e:
            err_target = self.stream if self.stream is not None else sys.stderr
            print(f"[ERROR] Logging failed: {e}", file=err_target, flush=True)
