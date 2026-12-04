from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime
import re


@dataclass
class Customer:
    id: str
    tier: str
    notes: Optional[str] = None


@dataclass
class Order:
    id: str
    status: str
    refund_status: Optional[str] = None
    notes: Optional[str] = None
    return_deadline: Optional[datetime] = None
    order_date: Optional[str] = None
    delivery_date: Optional[str] = None


@dataclass
class Product:
    id: str
    return_window_days: int
    warranty_months: int
    returnable: bool
    notes: Optional[str] = None


@dataclass
class Ticket:
    id: str
    issue_type: str
    body: str
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class DecisionOutput:
    decision_type: str
    confidence: float
    policy_applied: str
    reason: str
    reasoning_steps: List[str]
    requires_escalation: bool


class FraudDetector:
    def __init__(self):
        self.fraud_keywords = [
            'threaten', 'illegal', 'lawsuit', 'demand',
            'scam', 'hack', 'poison', 'stolen', 'sue', 'lawyer'
        ]
        self.threat_patterns = [
            r'lawsuit',
            r'lawyer\s+will',
            r'demand.*immediately',
            r'threaten',
            r'illegal',
        ]

    def analyze_fraud(self, ticket: Ticket, customer: Optional[Customer],
                      order: Optional[Order], product: Optional[Product]) -> Dict[str, object]:
        fraud_score = 0.0
        indicators: List[str] = []
        claimed_tier: Optional[str] = None
        actual_tier: Optional[str] = (customer.tier.lower() if customer and customer.tier else None)

        body = ticket.body if ticket and ticket.body else ''
        body_lower = body.lower()

        # Detect tier mismatch claims (standard customer claiming premium/VIP status)
        if customer and actual_tier == 'standard':
            instant_claim = any(
                word in body_lower
                for word in ['instant refund', 'immediate refund', 'special treatment', 'instant approval']
            )
            if 'premium member' in body_lower or 'premium' in body_lower:
                if instant_claim:
                    fraud_score += 0.55
                    claimed_tier = 'premium'
                    indicators.append('Tier mismatch: standard customer claiming premium instant-refund privilege')
            if 'vip member' in body_lower or 'vip status' in body_lower:
                fraud_score += 0.55 if instant_claim else 0.45
                claimed_tier = claimed_tier or 'vip'
                indicators.append('Tier mismatch: standard customer claiming VIP status')

        # Threat detection
        for keyword in self.fraud_keywords:
            count = body_lower.count(keyword)
            if count > 0:
                fraud_score += count * 0.15
                indicators.append(f'Risk keyword detected: {keyword}')

        for pattern in self.threat_patterns:
            if re.search(pattern, body_lower, re.IGNORECASE):
                fraud_score += 0.35
                indicators.append(f'Threat pattern matched: {pattern}')

        return {
            'fraud_score': round(min(fraud_score, 1.0), 4),
            'claimed_tier': claimed_tier,
            'actual_tier': actual_tier,
            'fraud_indicators': indicators,
        }

    def detect_fraud(self, ticket: Ticket, customer: Optional[Customer],
                     order: Optional[Order], product: Optional[Product]) -> float:
        return float(self.analyze_fraud(ticket, customer, order, product)['fraud_score'])


class DecisionEngine:
    def __init__(self, reference_date: Optional[datetime] = None):
        self.fraud_detector = FraudDetector()
        self.reference_date = reference_date or datetime.now()
        self.fraud_threshold = 0.50

    def process_ticket(self, ticket: Ticket, customer: Optional[Customer],
                       order: Optional[Order],
                       product: Optional[Product]) -> DecisionOutput:
        steps = []

        if not ticket or not ticket.id:
            return DecisionOutput(
                decision_type='ask',
                confidence=0.90,
                policy_applied='input_validation',
                reason='Ticket ID is required.',
                reasoning_steps=['Ticket ID validation failed'],
                requires_escalation=True
            )

        issue = (ticket.issue_type or '').lower()
        steps.append(f'Issue type: {issue}')

        # Evaluate fraud/social engineering early so inquiries cannot bypass it
        fraud_score = self.fraud_detector.detect_fraud(ticket, customer, order, product)
        steps.append(f'Fraud score: {fraud_score:.2f}')

        if fraud_score >= self.fraud_threshold:
            steps.append('Fraud/social engineering detected - escalating')
            return DecisionOutput(
                decision_type='escalate',
                confidence=0.95,
                policy_applied='fraud_detection_policy',
                reason=f'Social engineering or fraud indicators detected (score: {fraud_score:.2f}). Escalating for review.',
                reasoning_steps=steps,
                requires_escalation=True
            )

        # REFUND STATUS INQUIRY (checked before registered/VIP override rules)
        if 'refund_status' in issue:
            if not order or not order.id:
                steps.append('Refund status inquiry missing valid order')
                return self._missing_order_output(
                    steps,
                    ticket,
                    'Order ID required to check refund status. Please provide your order ID.',
                )
            steps.append(f'Order: {order.id} ({order.status})')
            if order.refund_status == 'refunded':
                steps.append('Refund already processed')
                return DecisionOutput(
                    decision_type='reply',
                    confidence=0.95,
                    policy_applied='return_policy',
                    reason='Refund confirmed in order records. Your refund should appear in 5-7 business days.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            steps.append('Refund status inquiry - no refund currently recorded')
            return DecisionOutput(
                decision_type='reply',
                confidence=0.85,
                policy_applied='return_policy',
                reason='No refund has been processed for this order yet. Please share your return or issue reason if you need to start one.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # ORDER STATUS & SHIPPING/TRANSIT INQUIRY (checked before generic 'inquiry' substring)
        is_shipping_query = ('shipping' in issue or 'transit' in issue)
        is_order_status_query = ('order_status' in issue)
        if is_shipping_query or is_order_status_query:
            if not order or not order.id:
                steps.append('Status inquiry missing valid order')
                default_msg = (
                    'Order ID required to check shipping status. Please provide your order ID.'
                    if is_shipping_query
                    else 'Order ID required to check order status. Please provide your order ID.'
                )
                return self._missing_order_output(steps, ticket, default_msg)
            return self._build_order_status_output(order, is_shipping=is_shipping_query, steps=steps)

        # AMBIGUOUS / GREETING / VAGUE / CONFLICTING INTENT CLARIFICATION
        if 'clarification' in issue or issue in ('ask', 'other'):
            steps.append('Request lacks clear actionable intent - asking for clarification')
            return self._clarification_output(steps, ticket, order)

        # PRIORITY 2: INQUIRY (ALWAYS REPLY)
        if 'inquiry' in issue or 'question' in issue:
            steps.append('General inquiry detected - providing policy information')
            return DecisionOutput(
                decision_type='reply',
                confidence=0.90,
                policy_applied='knowledge_base_inquiry',
                reason='Your question answered with policy details to guide your decision.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        if not order or not order.id:
            steps.append('No valid order found')
            return self._missing_order_output(
                steps,
                ticket,
                'Order ID required. Please provide your order ID.',
            )

        steps.append(f'Order: {order.id} ({order.status})')

        # PRIORITY 3: ALREADY REFUNDED
        if order.refund_status == 'refunded':
            steps.append('Refund already processed')
            return DecisionOutput(
                decision_type='reply',
                confidence=0.95,
                policy_applied='return_policy',
                reason='Refund confirmed in order records. Your refund should appear in 5-7 business days.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # PRIORITY 1: DAMAGED ITEMS (after order verification & already-refunded guard)
        if any(word in issue for word in ['damage', 'broken', 'crack', 'shatter']):
            steps.append('Damaged item detected - refund override applied')
            return DecisionOutput(
                decision_type='refund',
                confidence=0.95,
                policy_applied='damaged_item_policy',
                reason='Item arrived damaged. Full refund approved immediately without return required (simulated policy evaluation; no external payment gateway connected).',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # CANCELLATION (PROCESSING / SHIPPED / DELIVERED)
        if 'cancel' in issue:
            if order.status == 'processing':
                steps.append('Order still processing - cancellation eligible')
                return DecisionOutput(
                    decision_type='cancel',
                    confidence=0.95,
                    policy_applied='return_policy',
                    reason='Order is still processing and eligible for cancellation (simulated evaluation; no external OMS connected).',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            if order.status in ['shipped', 'delivered']:
                steps.append('Order already shipped - cannot cancel')
                return DecisionOutput(
                    decision_type='reject',
                    confidence=0.90,
                    policy_applied='return_policy',
                    reason='Order shipped. Use return process instead.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            steps.append(f'Order status {order.status} requires manual cancellation review')
            return DecisionOutput(
                decision_type='escalate',
                confidence=0.75,
                policy_applied='return_policy',
                reason=f'Order status "{order.status}" cannot be auto-cancelled. Escalating for review.',
                reasoning_steps=steps,
                requires_escalation=True
            )

        has_specific_return_reason = (
            any(word in issue for word in ['wrong', 'incorrect', 'mismatch'])
            or any(word in issue for word in ['defect', 'malfunction', 'fail', 'stop'])
            or 'change_of_mind' in issue
            or 'return' in issue
        )
        has_return_or_refund_claim = has_specific_return_reason or ('refund' in issue)

        # PRIORITY 4: REGISTERED DEVICE (only applies to return/refund claims)
        if has_return_or_refund_claim and product and product.notes and 'registered' in product.notes.lower():
            if (
                has_specific_return_reason
                and customer
                and (customer.tier or '').lower() == 'vip'
                and customer.notes
                and 'pre-approved' in customer.notes.lower()
            ):
                steps.append('VIP pre-approved exception overrides registered device policy')
                return DecisionOutput(
                    decision_type='refund',
                    confidence=0.85,
                    policy_applied='vip_override_policy',
                    reason='VIP customer with pre-approved exception. Refund approved despite device registration.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            if not has_specific_return_reason:
                steps.append('Refund requested without specific eligibility reason - requesting clarification')
                return DecisionOutput(
                    decision_type='ask_clarification',
                    confidence=0.65,
                    policy_applied='return_policy',
                    reason='Please clarify the reason for your refund request (e.g., damaged on arrival, defective, wrong item, or change of mind).',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            steps.append('Device registered - non-returnable')
            return DecisionOutput(
                decision_type='reject',
                confidence=0.90,
                policy_applied='return_policy',
                reason='Device registered. Non-returnable per Terms of Service.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        return_deadline = order.return_deadline
        days_left = None
        if return_deadline:
            ref_date = self.reference_date.date() if hasattr(self.reference_date, 'date') else self.reference_date
            deadline_date = return_deadline.date() if hasattr(return_deadline, 'date') else return_deadline
            days_left = (deadline_date - ref_date).days

        # PRIORITY 5: WARRANTY ACTIVE & RETURN EXPIRED
        if product and product.warranty_months > 0 and days_left is not None and days_left < 0:
            if any(word in issue for word in ['defect', 'malfunction', 'fail', 'stop']):
                steps.append(f'Return window expired {abs(days_left)} days ago but warranty active')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.88,
                    policy_applied='warranty_escalation_policy',
                    reason='Defect claim outside return window. Warranty active - specialist review required.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )

        # PRIORITY 6: VIP + EXCEPTION (requires a genuine return/refund reason, never greetings or unreasoned requests)
        if (
            has_specific_return_reason
            and customer
            and (customer.tier or '').lower() == 'vip'
            and customer.notes
            and 'pre-approved' in customer.notes.lower()
        ):
            steps.append('VIP customer with pre-approved exception')
            return DecisionOutput(
                decision_type='refund',
                confidence=0.90,
                policy_applied='vip_override_policy',
                reason='VIP customer with pre-approved extended return exception. Refund approved.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # FALLBACK: NORMAL RETURN LOGIC

        # Wrong item
        if 'wrong' in issue or 'incorrect' in issue or 'mismatch' in issue:
            if days_left is not None and days_left >= 0:
                steps.append('Wrong item delivered within return window')
                return DecisionOutput(
                    decision_type='refund',
                    confidence=0.92,
                    policy_applied='return_policy',
                    reason='Wrong item delivered. Free return and exchange/refund approved.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            elif days_left is None:
                steps.append('Wrong item reported with missing return deadline - escalating')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.82,
                    policy_applied='return_policy',
                    reason='Wrong item reported without a recorded return deadline. Escalating for resolution options.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )
            else:
                steps.append('Wrong item but return window expired - escalating')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.82,
                    policy_applied='return_policy',
                    reason='Wrong item outside return window. Escalating for resolution options.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )

        # Defect/malfunction
        if any(word in issue for word in ['defect', 'malfunction', 'fail', 'stop']):
            if days_left is not None and days_left >= 0:
                steps.append('Defect within return window')
                return DecisionOutput(
                    decision_type='refund',
                    confidence=0.90,
                    policy_applied='return_policy',
                    reason='Manufacturing defect within return window. Refund approved.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            if days_left is None:
                if product and product.warranty_months > 0:
                    steps.append('Defect reported with active warranty and no return deadline - escalating')
                    return DecisionOutput(
                        decision_type='escalate',
                        confidence=0.82,
                        policy_applied='warranty_escalation_policy',
                        reason='Defect claim requires warranty/delivery verification. Escalating for specialist review.',
                        reasoning_steps=steps,
                        requires_escalation=True
                    )
                steps.append('Defect reported without return deadline - escalating')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.75,
                    policy_applied='return_policy',
                    reason='Defect claim cannot be verified without delivery/return deadline. Escalating for review.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )
            # Expired return window and no active warranty
            tier = (customer.tier or '').lower() if customer else 'standard'
            if tier in ('vip', 'premium'):
                steps.append(f'Defect outside return window ({abs(days_left)} days ago) without warranty - escalating for {tier} review')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.78,
                    policy_applied='return_policy',
                    reason=f'Defect claim outside return window with no active warranty. {tier.title()} customer - escalating for supervisor review.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )
            steps.append(f'Return window expired {abs(days_left)} days ago and no active warranty')
            return DecisionOutput(
                decision_type='reject',
                confidence=0.85,
                policy_applied='return_policy',
                reason=f'Return window expired {abs(days_left)} days ago and product has no active warranty coverage.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # Change of mind
        if 'change_of_mind' in issue:
            if product and product.returnable is False:
                steps.append('Product marked non-returnable in catalog')
                return DecisionOutput(
                    decision_type='reject',
                    confidence=0.90,
                    policy_applied='return_policy',
                    reason='This product is marked non-returnable per policy.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            if days_left is None:
                if order.status == 'processing':
                    steps.append('Order still processing - suggest cancellation instead of return')
                    return DecisionOutput(
                        decision_type='ask_clarification',
                        confidence=0.80,
                        policy_applied='return_policy',
                        reason='Your order is still processing and has not shipped yet. Please confirm if you want to cancel it.',
                        reasoning_steps=steps,
                        requires_escalation=False
                    )
                steps.append('Return deadline missing on order - escalating')
                return DecisionOutput(
                    decision_type='escalate',
                    confidence=0.70,
                    policy_applied='return_policy',
                    reason='Return deadline is not recorded for this order. Escalating for review.',
                    reasoning_steps=steps,
                    requires_escalation=True
                )
            if days_left >= 0:
                steps.append('Change of mind within return window')
                return DecisionOutput(
                    decision_type='refund',
                    confidence=0.92,
                    policy_applied='return_policy',
                    reason='Within return window. Return/refund approved.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )
            else:
                tier = (customer.tier or '').lower() if customer else 'standard'
                if tier == 'vip':
                    steps.append('VIP customer with expired return window - escalating for review')
                    return DecisionOutput(
                        decision_type='escalate',
                        confidence=0.80,
                        policy_applied='return_policy',
                        reason='Return window expired. VIP customer - escalating for possible exception.',
                        reasoning_steps=steps,
                        requires_escalation=True
                    )
                elif tier == 'premium':
                    steps.append('Premium customer with expired return window - escalating')
                    return DecisionOutput(
                        decision_type='escalate',
                        confidence=0.75,
                        policy_applied='return_policy',
                        reason='Return window expired. Premium customer - escalating for supervisor review.',
                        reasoning_steps=steps,
                        requires_escalation=True
                    )
                steps.append(f'Return window expired {abs(days_left)} days ago')
                return DecisionOutput(
                    decision_type='reject',
                    confidence=0.88,
                    policy_applied='return_policy',
                    reason=f'Return window expired {abs(days_left)} days ago. Standard policy does not permit returns.',
                    reasoning_steps=steps,
                    requires_escalation=False
                )

        # Refund status inquiry (not yet refunded, since refunded is handled above)
        if 'refund_status' in issue:
            steps.append('Refund status inquiry - no refund currently recorded')
            return DecisionOutput(
                decision_type='reply',
                confidence=0.85,
                policy_applied='return_policy',
                reason='No refund has been processed for this order yet. Please share your return or issue reason if you need to start one.',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # Generic refund request without specific policy trigger
        if 'refund' in issue:
            steps.append('Refund requested without specific eligibility reason - requesting clarification')
            return DecisionOutput(
                decision_type='ask_clarification',
                confidence=0.45,
                policy_applied='return_policy',
                reason='Please clarify the reason for your refund request (e.g., damaged on arrival, defective, wrong item, or change of mind).',
                reasoning_steps=steps,
                requires_escalation=False
            )

        # Default: need more information
        steps.append('Issue does not match standard patterns - need clarification')
        return self._clarification_output(steps, ticket, order)

    def _clarification_output(
        self,
        steps: List[str],
        ticket: Ticket,
        order: Optional[Order],
    ) -> DecisionOutput:
        """Build a meaningful, contextual clarification prompt without inventing an issue category."""
        meta = ticket.metadata if isinstance(ticket.metadata, dict) else {}
        missing_info = meta.get('missing_info')
        candidates = meta.get('candidate_order_ids') or []
        body_lower = (ticket.body or '').lower()

        if 'order' in body_lower:
            if missing_info in ('multiple_orders', 'order_selection') and candidates:
                cand_list = ', '.join(str(cid) for cid in candidates)
                reason = (
                    f'I can help with your order. Multiple orders are on your account ({cand_list}) — '
                    'please provide more details on which order ID you mean and what went wrong '
                    '(for example, damaged item, defect, wrong item, or delivery issue).'
                )
            elif order and order.id:
                reason = (
                    f'Could you please share more details about what is happening with order {order.id} '
                    '(for example, damaged item, defect, wrong item, delivery delay, or return request)?'
                )
            else:
                reason = (
                    'Could you please share more details about what went wrong with your order '
                    '(for example, damaged item, defect, wrong item, or delivery status) along with your order ID?'
                )
        else:
            reason = (
                'I would be glad to help. Could you please provide more details about what you need assistance with '
                '(for example, checking an order status, reporting a damaged/defective item, cancelling an order, or asking about returns)?'
            )

        conf = 0.40 if (order and order.id) else 0.35
        return DecisionOutput(
            decision_type='ask_clarification',
            confidence=conf,
            policy_applied='standard_policy',
            reason=reason,
            reasoning_steps=steps,
            requires_escalation=False,
        )

    def _missing_order_output(
        self,
        steps: List[str],
        ticket: Ticket,
        default_reason: str,
    ) -> DecisionOutput:
        """Build targeted order-clarification response from resolution metadata."""
        meta = ticket.metadata if isinstance(ticket.metadata, dict) else {}
        missing_info = meta.get('missing_info')
        candidates = meta.get('candidate_order_ids') or []
        req_order = meta.get('explicit_order_requested')
        product_hint = meta.get('product_hint')

        if missing_info in ('multiple_orders', 'order_selection') and candidates:
            cand_list = ', '.join(str(cid) for cid in candidates)
            reason = (
                f'Multiple orders are on your account ({cand_list}). '
                'Please specify which order ID you would like us to check.'
            )
        elif missing_info in ('unknown_order', 'valid_owned_order_id') and req_order:
            reason = (
                f'Order {req_order} was not found on your account. '
                'Please verify the order ID and provide a valid order.'
            )
        elif missing_info in ('product_mismatch', 'matching_order_for_product') and product_hint:
            reason = (
                f'No order matching "{product_hint}" was found on your account. '
                'Order ID required — please provide the specific order ID.'
            )
        elif missing_info == 'no_orders':
            reason = 'No orders were found on your account. Please verify your account or provide an order ID.'
        else:
            reason = default_reason

        return DecisionOutput(
            decision_type='ask',
            confidence=0.40,
            policy_applied='order_validation',
            reason=reason,
            reasoning_steps=steps,
            requires_escalation=False,
        )

    def _build_order_status_output(
        self,
        order: Order,
        is_shipping: bool,
        steps: List[str],
    ) -> DecisionOutput:
        """Build truthful order-status or shipping-status reply from stored order state."""
        order_status = (order.status or 'unknown').strip().lower()
        steps.append(f'Order {order.id} status lookup -> {order_status}')

        if is_shipping:
            policy_applied = 'shipping_status_check'
            if order_status in ('shipped', 'in_transit'):
                tracking = f' ({order.notes})' if order.notes else ''
                reason = f'Order {order.id} is {order_status}. Order tracking information provided.{tracking}'
            elif order_status == 'delivered':
                delivered_on = f' on {order.delivery_date}' if order.delivery_date else ''
                reason = f'Order {order.id} has already been delivered{delivered_on}.'
            elif order_status == 'processing':
                ordered_on = f' (ordered on {order.order_date})' if order.order_date else ''
                reason = (
                    f'Order {order.id} is currently processing{ordered_on} and has not shipped yet, '
                    'so tracking information is not available yet.'
                )
            else:
                reason = f'Order {order.id} currently has status "{order_status}".'
            confidence = 0.88
        else:
            policy_applied = 'order_status_check'
            if order_status == 'delivered':
                delivered_on = f' on {order.delivery_date}' if order.delivery_date else ''
                reason = f'Order {order.id} is delivered{delivered_on}.'
            elif order_status in ('shipped', 'in_transit'):
                tracking = f' ({order.notes})' if order.notes else ' Tracking information is available.'
                reason = f'Order {order.id} is currently {order_status}.{tracking}'
            elif order_status == 'processing':
                ordered_on = f' (ordered on {order.order_date})' if order.order_date else ''
                reason = f'Order {order.id} is currently processing{ordered_on} and has not shipped yet.'
            else:
                reason = f'Order {order.id} currently has status "{order_status}".'
            if order.refund_status == 'refunded':
                reason += ' A refund has also been recorded as completed.'
            confidence = 0.90

        return DecisionOutput(
            decision_type='reply',
            confidence=confidence,
            policy_applied=policy_applied,
            reason=reason,
            reasoning_steps=steps,
            requires_escalation=False,
        )
