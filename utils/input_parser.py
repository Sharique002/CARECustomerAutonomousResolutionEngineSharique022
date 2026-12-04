# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Input Parser
# Description: Parses natural language user input into structured data
# =========================================================

import re
from typing import Any, Dict, List, Optional, Tuple


class InputParser:
    """Parse natural language user input into structured intents, entities, and evidence-based confidence."""

    _CONTRACTION_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"\bwhere's\b", re.IGNORECASE), "where is"),
        (re.compile(r"\bwhat's\b", re.IGNORECASE), "what is"),
        (re.compile(r"\bit's\b", re.IGNORECASE), "it is"),
        (re.compile(r"\bi've\b", re.IGNORECASE), "i have"),
        (re.compile(r"\bi'd\b", re.IGNORECASE), "i would"),
        (re.compile(r"\bthere's\b", re.IGNORECASE), "there is"),
        (re.compile(r"\bisn'?t\b", re.IGNORECASE), "is not"),
        (re.compile(r"\bdoesn'?t\b", re.IGNORECASE), "does not"),
        (re.compile(r"\bdidn'?t\b", re.IGNORECASE), "did not"),
        (re.compile(r"\bhaven'?t\b", re.IGNORECASE), "have not"),
        (re.compile(r"\bdon'?t\b", re.IGNORECASE), "do not"),
        (re.compile(r"\bcan'?t\b", re.IGNORECASE), "can not"),
        (re.compile(r"\bwon'?t\b", re.IGNORECASE), "will not"),
        (re.compile(r"\bcancelled\b", re.IGNORECASE), "canceled"),
        (re.compile(r"\bcolour\b", re.IGNORECASE), "color"),
    )

    _GREETING_RE = re.compile(
        r"^(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|greetings|yo|sup)[!?. ]*$"
    )

    _CONFLICT_PATTERNS: Tuple[re.Pattern[str], ...] = (
        re.compile(r"\bshould\s+i\s+cancel\s+or\b"),
        re.compile(r"\bcancel\s+or\s+(?:keep|return|refund)\b"),
        re.compile(r"\b(?:keep|hold)\s+it\s+or\b"),
        re.compile(r"\beither\s+cancel\b"),
        re.compile(r"\bnot\s+sure\s+whether\s+to\b"),
        re.compile(r"\bcan\s+not\s+decide\b|\bcannot\s+decide\b"),
        re.compile(r"\bcancel\b.*\bbut\b.*\bdo\s+not\s+cancel\b"),
        re.compile(r"\bdo\s+not\s+cancel\s+(?:it\s+)?yet\b"),
        re.compile(r"\bhold\s+off\s+on\s+canceling\b|\bhold\s+off\s+on\s+cancel\b"),
    )

    _CATEGORY_PATTERNS: Tuple[Tuple[str, Tuple[re.Pattern[str], ...]], ...] = (
        (
            "damaged",
            (
                re.compile(r"\bdamaged\s+on\s+arrival\b"),
                re.compile(r"\barrived\s+damaged\b|\bcame\s+damaged\b"),
                re.compile(r"\bbroken\s+on\s+arrival\b|\bcame\s+broken\b"),
                re.compile(r"\bwater\s+damage\b"),
                re.compile(r"\b(?:damaged|cracked|shattered|dented|crushed)\b"),
            ),
        ),
        (
            "wrong_item",
            (
                re.compile(r"\bwrong\s+(?:size|color|item|product|variant)\b"),
                re.compile(r"\bsent\s+(?:the\s+)?wrong\b"),
                re.compile(r"\breceived\s+(?:the\s+)?wrong\b"),
                re.compile(r"\bnot\s+what\s+i\s+ordered\b"),
                re.compile(r"\bdifferent\s+(?:item|product)\b"),
                re.compile(r"\b(?:size|color)\s+mismatch\b"),
                re.compile(r"\bincorrect\s+(?:item|product)\b"),
            ),
        ),
        (
            "cancellation",
            (
                re.compile(r"\bcancel\s+(?:my\s+|the\s+|an\s+|this\s+)?order\b"),
                re.compile(r"\bcancel\s+ord-\d+\b"),
                re.compile(r"\bcancellation\b"),
                re.compile(r"\bdo\s+not\s+ship\b"),
                re.compile(r"\bbefore\s+it\s+ships\b|\bcancel\s+before\s+shipping\b"),
                re.compile(r"\b(?:want|would\s+like|need)\s+to\s+cancel\b|\bplease\s+cancel\b"),
            ),
        ),
        (
            "refund_status",
            (
                re.compile(r"\brefund\s+status\b|\bstatus\s+of\s+(?:my\s+|the\s+)?refund\b"),
                re.compile(r"\bwhere\s+is\s+(?:my\s+)?refund\b|\bwhere\s+is\s+my\s+money\b"),
                re.compile(r"\brefund\s+(?:pending|complete|completed|processed|issued|went\s+through)\b"),
                re.compile(r"\bcheck\s+(?:my\s+|the\s+)?refund\b"),
                re.compile(r"\b(?:has|did)\s+(?:my\s+)?refund\b"),
            ),
        ),
        (
            "shipping_inquiry",
            (
                re.compile(r"\bwhere\s+is\s+(?:my\s+|the\s+)?(?:order|purchase|shipment|package|parcel)\b"),
                re.compile(r"\b(?:tracking\s+number|shipping\s+status|delivery\s+status|shipping\s+update)\b"),
                re.compile(r"\b(?:when\s+will\s+(?:it|my\s+order|my\s+package)\s+arrive|how\s+long\s+to\s+deliver)\b"),
                re.compile(r"\b(?:shipping|delivery)\s+(?:issue|problem|delay)\b"),
                re.compile(r"\bhave\s+not\s+received\b|\bnever\s+received\b|\bnot\s+arrived\b"),
                re.compile(r"\b(?:shipment|package|in\s+transit)\b"),
            ),
        ),
        (
            "order_status",
            (
                re.compile(r"\border\s+status\b"),
                re.compile(r"\b(?:current\s+)?status\s+of\s+(?:my\s+|the\s+)?(?:order|purchase|ord-\d+)\b"),
                re.compile(r"\b(?:check|checking|track|tracking)\s+(?:my\s+|the\s+)?(?:order|purchase)\b"),
                re.compile(r"\b(?:check|checking|track|tracking|status|lookup|look\s+up|find|inspect)\s+(?:order\s+)?ord-\d+\b"),
                re.compile(r"\bupdate\s+on\s+(?:my\s+|the\s+)?(?:order|purchase|ord-\d+)\b"),
                re.compile(r"\bwhat\s+happened\s+to\s+(?:my\s+|the\s+)?(?:order|purchase)\b"),
                re.compile(r"\bhas\s+(?:my\s+order|the\s+order|it|ord-\d+)\s+(?:been\s+)?(?:shipped|delivered)\b"),
                re.compile(r"\bis\s+(?:my\s+order|the\s+order|it|ord-\d+)\s+(?:still\s+)?(?:processing|shipped|in\s+transit|delivered)\b"),
                re.compile(r"\bord-\d+\s+status\b"),
            ),
        ),
        (
            "defective",
            (
                re.compile(r"\bstopped\s+working\b|\bdoes\s+not\s+work\b|\bnot\s+working\b"),
                re.compile(r"\b(?:broken|defect|defective|malfunction|malfunctioning|fault|faulty)\b"),
                re.compile(r"\bdoes\s+not\s+heat\b|\bnot\s+heating\b|\bnot\s+functioning\b"),
                re.compile(r"\b(?:product|device|item|hardware)\s+(?:failed|failure|issue|problem)\b"),
            ),
        ),
        (
            "change_of_mind",
            (
                re.compile(r"\bchanged\s+my\s+mind\b|\bchange\s+of\s+mind\b"),
                re.compile(r"\bno\s+longer\s+(?:need|want)\b"),
                re.compile(r"\bdo\s+not\s+(?:like|want)\b"),
                re.compile(r"\breturn\s+(?:it|my\s+order|order|this)\b|\bsend\s+it\s+back\b"),
                re.compile(r"\b(?:not\s+satisfied|not\s+happy|regret)\b"),
                re.compile(r"\blike\s+to\s+return\b|\bwant\s+to\s+return\b"),
            ),
        ),
    )

    _POLICY_INQUIRY_RE = re.compile(
        r"\b(?:"
        r"(?:return|refund|warranty|exchange|shipping)\s+policy"
        r"|policy\s+details"
        r"|what\s+(?:is|are)\s+your\b.*?\b(?:policy|warranty|return\s+window|hours)"
        r"|do\s+you\s+offer\s+exchanges"
        r"|how\s+do(?:es)?\s+(?:returns?|refunds?|exchanges?|warranty)\s+work"
        r"|how\s+long\s+(?:is|are|do|does|will)\b.*?\b(?:return\s+window|refunds?|returns?|shipping|delivery|warranty)"
        r"|(?:what|which)\s+items\b.*?\b(?:returnable|eligible|covered)"
        r"|what\s+(?:is\s+)?covered\s+under\s+warranty"
        r")\b"
    )

    _AMBIGUOUS_DISSATISFACTION_RE = re.compile(
        r"\bnot\s+what\s+i\s+wanted\b"
    )

    _VAGUE_HELP_RE = re.compile(
        r"^(?:(?:hey|hi|hello)[,\s]+)*(?:i\s+)?(?:(?:just|really)\s+)?(?:can\s+you\s+|need\s+)?help(?:\s+me)?(?:\s+with\s+(?:my\s+|the\s+)?(?:order|thing(?:\s+i\s+got)?|item|purchase))?[?.! ]*$"
    )

    PRODUCT_KEYWORDS = {
        "headphones": ("headphones", "earbuds", "earphones"),
        "shoes": ("running shoes", "shoes", "sneakers", "footwear"),
        "coffee": ("coffee maker", "brewmaster", "coffee"),
        "watch": ("smart watch", "smartwatch", "pulsex", "watch"),
        "laptop": ("laptop stand", "laptop", "stand"),
        "lamp": ("desk lamp", "lamp"),
        "speakers": ("bluetooth speaker", "bluetooth speakers", "speaker", "speakers"),
        "mouse": ("wireless mouse", "mouse"),
        "case": ("phone case",),
    }

    @classmethod
    def _normalize_text(cls, raw_text: str) -> str:
        collapsed = re.sub(r"\s+", " ", raw_text.strip().lower())
        for pattern, replacement in cls._CONTRACTION_REPLACEMENTS:
            collapsed = pattern.sub(replacement, collapsed)
        return re.sub(r"\s+", " ", collapsed).strip()

    @classmethod
    def parse_user_input(cls, text: str) -> Dict[str, Any]:
        safe_text = text if isinstance(text, str) else ""
        normalized = cls._normalize_text(safe_text)

        if not normalized:
            return {
                "issue_type": "ask_clarification",
                "intent": "clarification",
                "product_hint": None,
                "order_id_hint": None,
                "urgency": "normal",
                "is_conflicting": False,
                "is_ambiguous": True,
                "is_policy_question": False,
                "raw_text": safe_text,
                "confidence": 0.0,
            }

        order_id_hint = cls._detect_order_id_hint(safe_text)
        product_hint = cls._detect_product_hint(normalized)
        urgency = cls._detect_urgency(normalized)
        intent = cls._detect_intent(normalized)

        issue_type, flags = cls._detect_issue_type(normalized, intent, order_id_hint)
        if issue_type == "order_status":
            intent = "order_status_inquiry"
        elif issue_type == "refund_status":
            intent = "refund_status_inquiry"
        elif issue_type == "ask_clarification":
            intent = "clarification"

        confidence = cls._calculate_confidence(
            normalized=normalized,
            issue_type=issue_type,
            intent=intent,
            product_hint=product_hint,
            order_id_hint=order_id_hint,
            is_conflicting=flags["is_conflicting"],
            is_ambiguous=flags["is_ambiguous"],
        )

        return {
            "issue_type": issue_type,
            "intent": intent,
            "product_hint": product_hint,
            "order_id_hint": order_id_hint,
            "urgency": urgency,
            "is_conflicting": flags["is_conflicting"],
            "is_ambiguous": flags["is_ambiguous"],
            "is_policy_question": flags["is_policy_question"],
            "raw_text": safe_text,
            "confidence": confidence,
        }

    @classmethod
    def _detect_issue_type(
        cls,
        normalized: str,
        intent: str = "inquiry",
        order_id_hint: Optional[str] = None,
    ) -> Tuple[str, Dict[str, bool]]:
        # Pure greetings should request clarification rather than policy actions
        if cls._GREETING_RE.fullmatch(normalized):
            return "ask_clarification", {
                "is_conflicting": False,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        # Explicit contradictory/conflicting phrases must ask for clarification
        if any(pat.search(normalized) for pat in cls._CONFLICT_PATTERNS):
            return "ask_clarification", {
                "is_conflicting": True,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        # Vague help request without a concrete question or actionable intent
        if cls._VAGUE_HELP_RE.fullmatch(normalized) and not order_id_hint:
            return "ask_clarification", {
                "is_conflicting": False,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        # Genuine policy FAQ questions (before return/warranty words falsely trigger product actions)
        if cls._POLICY_INQUIRY_RE.search(normalized):
            return "inquiry", {
                "is_conflicting": False,
                "is_ambiguous": False,
                "is_policy_question": True,
            }

        matched_categories: List[str] = []
        for category, patterns in cls._CATEGORY_PATTERNS:
            if category == "damaged" and re.search(r"\b(?:no|not|without)\s+damag", normalized):
                continue
            if any(pat.search(normalized) for pat in patterns):
                matched_categories.append(category)

        # Conflicting actionable combinations must ask for clarification
        if "cancellation" in matched_categories and (
            "refund_status" in matched_categories
            or "shipping_inquiry" in matched_categories
            or "order_status" in matched_categories
        ):
            return "ask_clarification", {
                "is_conflicting": True,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        if "damaged" in matched_categories and "change_of_mind" in matched_categories:
            return "ask_clarification", {
                "is_conflicting": True,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        if matched_categories:
            # Explicit 'refund_status' takes precedence over generic 'order_status' if both matched
            if (
                "refund_status" in matched_categories
                and "damaged" not in matched_categories
                and "wrong_item" not in matched_categories
            ):
                return "refund_status", {
                    "is_conflicting": False,
                    "is_ambiguous": False,
                    "is_policy_question": False,
                }
            return matched_categories[0], {
                "is_conflicting": False,
                "is_ambiguous": False,
                "is_policy_question": False,
            }

        # Explicit refund request without defect/damage/policy-question phrasing
        if intent == "refund_request":
            return "refund", {
                "is_conflicting": False,
                "is_ambiguous": False,
                "is_policy_question": False,
            }

        # Generic policy/question wording without actionable defect/order keywords
        if intent == "question" and re.search(
            r"\b(?:policy|warranty|exchange|return\s+window|how\s+long|what\s+is\s+your)\b",
            normalized,
        ):
            return "inquiry", {
                "is_conflicting": False,
                "is_ambiguous": False,
                "is_policy_question": True,
            }

        # Unqualified item dissatisfaction without explicit wrong_item/return phrasing stays low-confidence inquiry
        if cls._AMBIGUOUS_DISSATISFACTION_RE.search(normalized):
            return "inquiry", {
                "is_conflicting": False,
                "is_ambiguous": True,
                "is_policy_question": False,
            }

        # All other vague/unclassified requests ("I need some help with something.", "I have a problem.", etc.)
        # must request clarification rather than triggering generic knowledge-base answers.
        return "ask_clarification", {
            "is_conflicting": False,
            "is_ambiguous": True,
            "is_policy_question": False,
        }

    @staticmethod
    def _detect_order_id_hint(text: str) -> Optional[str]:
        match = re.search(r"\b(ORD-\d+)\b", text, re.IGNORECASE)
        return match.group(1).upper() if match else None

    @staticmethod
    def _detect_intent(normalized: str) -> str:
        if re.search(r"\b(?:refund|money back|full refund)\b", normalized):
            return "refund_request"
        if re.search(r"\b(?:complaint|angry|upset|frustrated|unacceptable|terrible|poor quality|disappointed|not acceptable)\b", normalized):
            return "complaint"
        if re.search(r"\b(?:question|how|what|when|where|explain|tell me|check|has|is)\b", normalized) or "?" in normalized:
            return "question"
        return "inquiry"

    @classmethod
    def _detect_product_hint(cls, normalized: str) -> Optional[str]:
        for product, keywords in cls.PRODUCT_KEYWORDS.items():
            for keyword in keywords:
                if re.search(rf"\b{re.escape(keyword)}\b", normalized):
                    return product
        return None

    @staticmethod
    def _detect_urgency(normalized: str) -> str:
        if re.search(
            r"\b(?:urgent|immediately|asap|right now|today|lawyer|dispute|chargeback|threat|critical)\b",
            normalized,
        ):
            return "high"
        return "normal"

    @staticmethod
    def _calculate_confidence(
        normalized: str,
        issue_type: str,
        intent: str,
        product_hint: Optional[str],
        order_id_hint: Optional[str] = None,
        is_conflicting: bool = False,
        is_ambiguous: bool = False,
    ) -> float:
        """
        Compute evidence-based parser confidence from signal clarity and entity evidence
        (not arbitrary character length).
        """
        confidence = 0.45

        clear_actionable_types = {
            "damaged",
            "wrong_item",
            "cancellation",
            "refund_status",
            "order_status",
            "shipping_inquiry",
            "defective",
            "change_of_mind",
        }
        if issue_type in clear_actionable_types:
            confidence += 0.30
        elif issue_type == "inquiry":
            confidence += 0.20
        elif issue_type == "refund":
            # Customer stated 'refund' clearly, though policy eligibility reason is still unspecified
            confidence += 0.15

        if order_id_hint:
            confidence += 0.15

        if product_hint:
            confidence += 0.10

        if is_conflicting:
            confidence = min(confidence - 0.25, 0.40)
        elif is_ambiguous or issue_type == "ask_clarification":
            confidence = min(confidence - 0.15, 0.45)

        return round(min(max(confidence, 0.0), 1.0), 2)


def parse_user_input(text: str) -> Dict[str, Any]:
    return InputParser.parse_user_input(text)
