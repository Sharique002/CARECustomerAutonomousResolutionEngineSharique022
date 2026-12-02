# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Input Parser
# Description: Parses natural language user input into structured data
# =========================================================

import re
from typing import Any, Dict, Optional
from datetime import datetime


class InputParser:
    """Parse natural language user input into structured data."""

    ISSUE_TYPE_KEYWORDS = {
        "damaged": [
            "damaged on arrival", "arrived damaged", "damaged", "cracked",
            "shattered", "dent", "bent", "crushed", "water damage", "broken on arrival"
        ],
        "defective": [
            "stopped working", "doesn't work", "doesnt work", "not working", "broken",
            "defect", "malfunctioning", "malfunction", "failed", "failure",
            "doesn't heat", "not heating", "fault", "not functioning", "isnt working", "isn't working"
        ],
        "wrong_item": [
            "wrong size", "wrong color", "wrong colour", "sent wrong",
            "received wrong", "wrong item", "not what i ordered", "different item", "size mismatch",
            "color mismatch", "colour mismatch", "wrong variant", "incorrect item"
        ],
        "change_of_mind": [
            "return it", "send it back", "don't like", "don't want",
            "changed my mind", "no longer need", "not satisfied", "not happy", "regret"
        ],
        "cancellation": [
            "cancel my order", "cancel order", "cancellation", "don't ship",
            "before it ships", "cancel before shipping", "want to cancel"
        ],
        "refund_status": [
            "refund status", "where is my refund", "refund pending",
            "refund complete", "where's my money", "refund went through"
        ],
        "shipping_inquiry": [
            "where is my order", "where is my shipment", "tracking number", "shipping status",
            "delivery status", "when will arrive", "how long to deliver",
            "shipping issue", "delivery issue", "haven't received", "shipment", "package"
        ],
        "inquiry": [
            "question", "how do i", "what is your", "can i", "do you",
            "return policy", "warranty", "information", "help"
        ]
    }

    INTENT_KEYWORDS = {
        "refund_request": [
            "refund", "money back", "refund request", "full refund"
        ],
        "complaint": [
            "complaint", "angry", "upset", "frustrated", "unacceptable",
            "terrible", "poor quality", "disappointed", "not acceptable"
        ],
        "question": [
            "question", "how", "what", "when", "explain", "tell me"
        ]
    }

    PRODUCT_KEYWORDS = {
        "headphones": ["headphones", "earbuds", "earphones", "audio"],
        "shoes": ["shoes", "running shoes", "sneakers", "footwear"],
        "coffee": ["coffee", "coffee maker", "brew", "brewmaster"],
        "watch": ["watch", "smart watch", "smartwatch", "pulsex"],
        "laptop": ["laptop", "stand", "laptop stand"],
        "lamp": ["lamp", "desk lamp"],
        "speakers": ["speakers", "bluetooth speaker"],
        "mouse": ["mouse", "wireless mouse"],
        "case": ["phone case"],
    }

    @staticmethod
    def parse_user_input(text: str) -> Dict[str, Any]:
        safe_text = text if isinstance(text, str) else ""
        text_lower = safe_text.lower().strip()

        if not text_lower:
            return {
                "issue_type": "inquiry",
                "intent": "inquiry",
                "product_hint": None,
                "order_id_hint": None,
                "urgency": "normal",
                "raw_text": safe_text,
                "confidence": 0.0
            }

        intent = InputParser._detect_intent(text_lower)
        issue_type = InputParser._detect_issue_type(text_lower, intent)
        product_hint = InputParser._detect_product_hint(text_lower)
        order_id_hint = InputParser._detect_order_id_hint(safe_text)
        urgency = InputParser._detect_urgency(text_lower)
        confidence = InputParser._calculate_confidence(text_lower, issue_type, intent, product_hint)

        return {
            "issue_type": issue_type,
            "intent": intent,
            "product_hint": product_hint,
            "order_id_hint": order_id_hint,
            "urgency": urgency,
            "raw_text": safe_text,
            "confidence": confidence
        }

    @staticmethod
    def _detect_issue_type(text_lower: str, intent: str = "inquiry") -> str:
        # Pure greetings should always request clarification rather than policy actions
        if re.fullmatch(
            r"(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|greetings|yo|sup)[!?. ]*",
            text_lower,
        ):
            return "ask_clarification"

        # Detect explicit conflicting/contradictory actionable intents (without overriding normal TKT-012 style cancellations)
        conflict_markers = (
            "should i cancel or",
            "cancel or keep",
            "cancel or return",
            "cancel or refund",
            "keep it or",
            "either cancel",
            "don't cancel",
            "do not cancel",
            "not sure whether to",
            "cannot decide",
            "can't decide",
        )
        if any(marker in text_lower for marker in conflict_markers):
            return "ask_clarification"

        # Check specific issue categories first; check shipping/refund_status/cancellation
        # before generic defect words so 'shipping issue' isn't misclassified as 'defective'.
        matched_categories = []
        ordered_types = [
            "damaged",
            "wrong_item",
            "cancellation",
            "refund_status",
            "shipping_inquiry",
            "defective",
            "change_of_mind",
        ]
        for issue_type in ordered_types:
            keywords = InputParser.ISSUE_TYPE_KEYWORDS.get(issue_type, [])
            for keyword in keywords:
                if keyword in text_lower:
                    matched_categories.append(issue_type)
                    break

        if "cancellation" in matched_categories and (
            "refund_status" in matched_categories or "shipping_inquiry" in matched_categories
        ):
            return "ask_clarification"

        if "damaged" in matched_categories and "change_of_mind" in matched_categories:
            return "ask_clarification"

        if matched_categories:
            return matched_categories[0]

        if any(word in text_lower for word in ("issue", "problem")) and not any(
            q in text_lower for q in ("policy", "how do", "what is", "question", "shipping", "delivery")
        ):
            return "defective"

        # Explicit refund request without defect/damage/policy-question phrasing
        if intent == "refund_request" and not any(
            q in text_lower for q in ("policy", "how do", "what is")
        ):
            return "refund"

        return "inquiry"

    @staticmethod
    def _detect_order_id_hint(text: str) -> Optional[str]:
        match = re.search(r"\b(ORD-\d+)\b", text, re.IGNORECASE)
        return match.group(1).upper() if match else None

    @staticmethod
    def _detect_intent(text_lower: str) -> str:
        for intent, keywords in InputParser.INTENT_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text_lower:
                    return intent
        return "inquiry"

    @staticmethod
    def _detect_product_hint(text_lower: str) -> Optional[str]:
        for product, keywords in InputParser.PRODUCT_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text_lower:
                    return product
        return None

    @staticmethod
    def _detect_urgency(text_lower: str) -> str:
        urgent_keywords = [
            "urgent", "immediately", "asap", "right now", "today",
            "lawyer", "dispute", "chargeback", "threat", "critical"
        ]
        for keyword in urgent_keywords:
            if keyword in text_lower:
                return "high"
        return "normal"

    @staticmethod
    def _calculate_confidence(text_lower: str, issue_type: str, intent: str, product_hint: Optional[str]) -> float:
        confidence = 0.5

        if len(text_lower) > 20:
            confidence += 0.1
        if len(text_lower) > 50:
            confidence += 0.1
        if len(text_lower) > 100:
            confidence += 0.05

        if product_hint:
            confidence += 0.2

        if issue_type != "inquiry":
            confidence += 0.15

        if intent == "refund_request" and not product_hint:
            confidence -= 0.15

        if issue_type == "inquiry" and intent == "inquiry":
            confidence -= 0.1

        return min(max(confidence, 0.0), 1.0)


def parse_user_input(text: str) -> Dict[str, any]:
    return InputParser.parse_user_input(text)
