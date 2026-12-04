# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Result Formatter
# Description: Formats results with enhanced fields
# =========================================================

from typing import Dict, Any, Optional
from tools.actions import execute_action
from utils.confidence_calculator import ConfidenceCalculator
from utils.decision_explainer import DecisionExplainer


class ResultFormatter:
    """Format results with confidence breakdown and explanations."""

    @staticmethod
    def format_result(
        base_result: Dict[str, Any],
        parsed_input: Dict[str, Any],
        customer: Optional[Dict[str, Any]],
        order: Optional[Dict[str, Any]],
        product: Optional[Dict[str, Any]],
        inferred: bool = False,
        demo_mode: bool = False
    ) -> Dict[str, Any]:
        """
        Enhance result with confidence breakdown and explanations.

        Returns enriched result dict with all required fields.
        """
        try:
            confidence_data = ConfidenceCalculator.calculate_breakdown(
                parsed_input,
                customer or {},
                order,
                product,
                inferred
            )

            decision_type = base_result.get("decision", "ask_clarification")
            calc_confidence = ConfidenceCalculator.validate_confidence(
                confidence_data.get("confidence", 0.5)
            )
            policy_applied = base_result.get("policy_applied", "standard_policy")

            # Preserve actual DecisionEngine confidence while honoring inference penalty
            engine_conf = base_result.get("confidence")
            if base_result.get("status") == "failed":
                confidence = 0.0
            elif isinstance(engine_conf, (int, float)) and engine_conf > 0:
                validated_engine_conf = ConfidenceCalculator.validate_confidence(float(engine_conf))
                if inferred and policy_applied != "fraud_detection_policy":
                    inf_penalty = float(confidence_data.get("confidence_breakdown", {}).get("inference_penalty", 0.0))
                    confidence = ConfidenceCalculator.validate_confidence(round(validated_engine_conf + inf_penalty, 2))
                else:
                    confidence = round(validated_engine_conf, 2)
            else:
                confidence = calc_confidence

            actions = list(base_result.get("actions") or [])
            reasoning_steps = list(base_result.get("reasoning_steps") or [])

            # TASK 1: Safe inference control (never downgrade fraud/escalation or factual read-only status lookups)
            is_read_only_status_lookup = (
                policy_applied in ("order_status_check", "shipping_status_check")
                or (
                    policy_applied == "return_policy"
                    and parsed_input.get("issue_type") == "refund_status"
                )
            )
            downgraded = False
            if (
                inferred
                and min(confidence, calc_confidence) < 0.7
                and decision_type not in ("escalate", "ask", "ask_clarification")
                and not is_read_only_status_lookup
            ):
                decision_type = "ask_clarification"
                policy_applied = "standard_policy"
                update_reason = "Insufficient confidence due to inferred order. Clarification required before decision."
                downgraded = True
                reasoning_steps.append(
                    "Decision downgraded to ask_clarification due to low confidence on inferred order (prior tentative action suppressed)"
                )
            else:
                update_reason = base_result.get("reason", "")

            # TASK 1 & Confidence Calibration: keep low confidence on downgraded / ambiguous / missing-info outcomes
            if downgraded:
                confidence = ConfidenceCalculator.validate_confidence(
                    min(confidence, calc_confidence, 0.45)
                )
            elif decision_type == "ask" and policy_applied in ("order_validation", "identity_validation"):
                confidence = ConfidenceCalculator.validate_confidence(min(confidence, 0.45))
            elif decision_type == "ask_clarification" and policy_applied != "fraud_detection_policy":
                confidence = ConfidenceCalculator.validate_confidence(
                    min(confidence, calc_confidence if parsed_input.get("is_ambiguous") else confidence, 0.45)
                )

            if decision_type in ("ask", "ask_clarification"):
                had_prior_actions = bool(actions)
                clar_actions = [
                    a for a in actions
                    if isinstance(a, dict) and a.get("action") in ("ask", "ask_clarification")
                ]
                if clar_actions:
                    actions = clar_actions
                elif downgraded or had_prior_actions:
                    class _ClarDecision:
                        def __init__(self, conf: float, reason_text: str):
                            self.confidence = conf
                            self.reason = reason_text

                    clar_res = execute_action(
                        decision_type,
                        {"ticket_id": base_result.get("ticket_id")},
                        customer,
                        order,
                        _ClarDecision(confidence, update_reason),
                    )
                    actions = [{"action": decision_type, "result": clar_res}]
                else:
                    actions = []

            breakdown = confidence_data.get("confidence_breakdown", {})
            confidence_reason = ConfidenceCalculator._generate_confidence_reason(
                confidence,
                breakdown.get("data_completeness", 0.0),
                breakdown.get("policy_clarity", 0.0),
                breakdown.get("risk_penalty", 0.0),
                breakdown.get("inference_penalty", 0.0),
                inferred,
            )

            explanation = DecisionExplainer.explain_decision(
                decision_type,
                parsed_input.get("issue_type", "inquiry"),
                customer.get("tier", "standard") if customer else "standard",
                confidence,
                inferred,
                policy_applied,
                order.get("status") if order else None,
                product.get("return_window_days", 0) if product else 0,
                product.get("warranty_months", 0) if product else 0
            )

            alternatives = DecisionExplainer.explain_alternatives(
                decision_type,
                parsed_input.get("issue_type", "inquiry"),
                customer.get("tier", "standard") if customer else "standard",
                confidence
            )

            # TASK 2 & 6: Add inference transparency to reasoning
            if inferred:
                if "Order inferred from recent purchase due to missing product details" not in reasoning_steps:
                    reasoning_steps = ["Order inferred from recent purchase due to missing product details"] + reasoning_steps

            action_status = ResultFormatter._derive_action_status(actions, decision_type, base_result.get("status"))
            result_state = ResultFormatter._derive_result_state(decision_type, action_status, base_result.get("status"))
            if downgraded:
                requires_escalation = False
            else:
                requires_escalation = bool(base_result.get("escalated", False)) or decision_type == "escalate"

            formatted = {
                "ticket_id": base_result.get("ticket_id"),
                "status": base_result.get("status", "completed"),
                "decision_type": decision_type,
                "confidence": confidence,
                "confidence_reason": confidence_reason,
                "confidence_breakdown": breakdown,
                "policy_applied": policy_applied,
                "reason": update_reason,
                "reasoning_steps": reasoning_steps,
                "inferred": inferred,
                "inference_used": inferred,
                "explanation": explanation,
                "alternatives": alternatives if demo_mode else "",
                "requires_escalation": requires_escalation,
                "actions": actions,
                "action_status": action_status,
                "result_state": result_state,
                "simulated": True,
                "tools_used": base_result.get("tools_used", []),
                "processing_time_ms": base_result.get("processing_time_ms"),
                "fraud_details": base_result.get("fraud_details"),
                "error": base_result.get("error"),
            }

            return formatted

        except Exception:
            return ResultFormatter._safe_fallback(inferred)

    @staticmethod
    def _derive_result_state(
        decision_type: str,
        action_status: str,
        ticket_status: Optional[str],
    ) -> str:
        if ticket_status == "failed" or action_status == "failed":
            return "failed"
        if decision_type in ("ask", "ask_clarification"):
            return "needs_info"
        if decision_type == "escalate" or action_status == "recommended":
            return "recommended"
        if decision_type == "reply":
            return "completed"
        if action_status == "pending":
            return "pending"
        return "simulated"

    @staticmethod
    def _derive_action_status(actions: list, decision_type: str, ticket_status: Optional[str]) -> str:
        if ticket_status == "failed":
            return "failed"
        if decision_type in ("ask", "ask_clarification"):
            return "pending"
        if actions:
            last_action = actions[-1]
            if isinstance(last_action, dict):
                res = last_action.get("result")
                if isinstance(res, dict):
                    if res.get("success") is False or res.get("status") == "failed":
                        return "failed"
                    if res.get("action_status"):
                        return str(res["action_status"])
                    if res.get("status"):
                        return str(res["status"])
        if decision_type == "escalate":
            return "recommended"
        if decision_type in ("ask", "ask_clarification"):
            return "pending"
        if decision_type == "reply":
            return "drafted"
        return "simulated"

    @staticmethod
    def _safe_fallback(inferred: bool = False) -> Dict[str, Any]:
        """Return safe fallback result with all required fields."""
        return {
            "decision_type": "ask_clarification",
            "confidence": 0.5,
            "confidence_reason": "Unable to assess confidence. Requesting clarification.",
            "confidence_breakdown": {
                "data_completeness": 0.5,
                "policy_clarity": 0.5,
                "risk_penalty": 0.0,
                "inference_penalty": -0.05 if inferred else 0.0
            },
            "policy_applied": "standard_policy",
            "reason": "Unable to process automatically. Requesting clarification.",
            "reasoning_steps": ["data_retrieval", "validation_failed", "fallback_to_clarification"],
            "inferred": inferred,
            "inference_used": inferred,
            "explanation": "System encountered uncertainty. Escalating to agent for clarification.",
            "alternatives": "",
            "requires_escalation": False,
            "actions": [],
            "action_status": "pending",
            "result_state": "needs_info",
            "simulated": True,
            "status": "fallback",
        }

    @staticmethod
    def format_for_demo(result: Dict[str, Any], expanded: bool = False) -> str:
        """Format result for demo output (compact by default, expanded optional)."""
        if expanded:
            return ResultFormatter._format_expanded_view(result)
        return ResultFormatter._format_compact_view(result)

    @staticmethod
    def _format_compact_view(result: Dict[str, Any]) -> str:
        """Compact demo view: only key fields."""
        lines = []

        lines.append("")
        lines.append("="*70)
        lines.append("CARE Decision")
        lines.append("="*70)
        lines.append("")

        decision = result.get('decision_type', 'N/A').upper()
        confidence = result.get('confidence', 0)
        policy = result.get('policy_applied', 'N/A').replace('_', ' ').title()
        reason = result.get('reason', 'N/A')

        lines.append(f"Decision:   {decision}")
        lines.append(f"Confidence: {confidence:.0%}")
        lines.append(f"Policy:     {policy}")
        lines.append("")
        lines.append(f"Reason:")

        for line in ResultFormatter._wrap_text(reason, 64):
            lines.append(f"  {line}")

        lines.append("")
        lines.append("="*70)
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _format_expanded_view(result: Dict[str, Any]) -> str:
        """Expanded view: all details including confidence breakdown."""
        lines = []

        lines.append("")
        lines.append("="*70)
        lines.append("CARE Decision Report (Expanded)")
        lines.append("="*70)
        lines.append("")

        lines.append(f"Decision:          {result.get('decision_type', 'N/A').upper()}")
        lines.append(f"Confidence:        {result.get('confidence', 0):.0%}")
        lines.append(f"Policy Applied:    {result.get('policy_applied', 'N/A').replace('_', ' ').title()}")
        lines.append(f"Requires Escalation: {result.get('requires_escalation', False)}")
        lines.append("")

        lines.append(f"Confidence Reason: {result.get('confidence_reason', 'N/A')}")
        lines.append("")

        breakdown = result.get("confidence_breakdown", {})
        if breakdown:
            lines.append("Confidence Breakdown:")
            lines.append(f"  Data Completeness:  {breakdown.get('data_completeness', 0):.2f}")
            lines.append(f"  Policy Clarity:     {breakdown.get('policy_clarity', 0):.2f}")
            lines.append(f"  Risk Penalty:       {breakdown.get('risk_penalty', 0):.2f}")
            lines.append(f"  Inference Penalty:  {breakdown.get('inference_penalty', 0):.2f}")
            lines.append("")

        if result.get("inferred"):
            lines.append("Note: Order inferred from recent purchase due to missing product details.")
            if result.get("inference_used"):
                lines.append("      Inference factored into confidence calculation.")
            lines.append("")

        lines.append("Reasoning Steps:")
        for step in result.get("reasoning_steps", []):
            lines.append(f"  • {step}")
        lines.append("")

        lines.append("Explanation:")
        lines.append(f"  {result.get('explanation', 'N/A')}")
        lines.append("")

        if result.get("alternatives"):
            lines.append("Alternatives:")
            lines.append(f"  {result.get('alternatives', 'N/A')}")
            lines.append("")

        lines.append("="*70)
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _wrap_text(text: str, width: int) -> list[str]:
        """Wrap text to specified width."""
        words = text.split()
        lines = []
        current_line = []

        for word in words:
            if sum(len(w) for w in current_line) + len(current_line) + len(word) <= width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [word]

        if current_line:
            lines.append(" ".join(current_line))

        return lines
