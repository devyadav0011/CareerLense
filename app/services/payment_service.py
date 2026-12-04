import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import requests

from ..config import Config
from ..models import CreditTransaction, Payment, PlatformSetting, Subscription, User, db


PROMO_CODES = {
    'CAREER50': {'discount_pct': 50, 'description': '50% promotional discount'},
    'NIMBLUX20': {'discount_pct': 20, 'description': 'NIMBLUX community 20% discount'},
    'STUDENT25': {'discount_pct': 25, 'description': 'Student 25% discount'},
}

DEFAULT_PLANS = {
    'free': {'name': 'Free', 'price_inr': 0, 'credits': 25},
    'pro': {'name': 'Pro', 'price_inr': 199, 'credits': 250},
    'elite': {'name': 'Elite', 'price_inr': 499, 'credits': 1000},
    'recruiter': {'name': 'CareerLense Hire Recruiter', 'price_inr': 1999, 'credits': 2500},
    'college': {'name': 'CareerLense Campus Institutional', 'price_inr': 4999, 'credits': 10000},
}


class PaymentService:
    """
    Razorpay subscription, checkout order, HMAC webhook verification, and credit ledger.
    Never trusts client-side payment status without server-side signature verification.
    """

    @classmethod
    def get_plans(cls) -> Dict[str, Any]:
        setting = db.session.get(PlatformSetting, 'pricing_plans')
        if setting and setting.value_json:
            return setting.value_json
        return DEFAULT_PLANS

    @classmethod
    def is_razorpay_configured(cls) -> bool:
        return bool(str(Config.get_runtime('RAZORPAY_KEY_ID', '')).strip() and str(Config.get_runtime('RAZORPAY_KEY_SECRET', '')).strip())

    @classmethod
    def create_checkout_order(cls, user_id: int, plan_code: str, promo_code: Optional[str] = None) -> Dict[str, Any]:
        plans = cls.get_plans()
        plan = plans.get(plan_code) or DEFAULT_PLANS.get(plan_code)
        if not plan:
            raise ValueError('Invalid plan code.')

        price_inr = int(plan.get('price_inr', 0))
        applied_promo = None
        if promo_code:
            promo = PROMO_CODES.get(promo_code.strip().upper())
            if promo:
                applied_promo = promo_code.strip().upper()
                price_inr = max(0, int(round(price_inr * (100 - promo['discount_pct']) / 100.0)))

        amount_paise = price_inr * 100
        if amount_paise == 0:
            # Free plan activation
            user = db.session.get(User, user_id)
            if user:
                user.plan_tier = plan_code
                db.session.commit()
            return {'free_activation': True, 'plan_code': plan_code, 'amount_paise': 0}

        if cls.is_razorpay_configured():
            key_id = str(Config.get_runtime('RAZORPAY_KEY_ID', '')).strip()
            key_sec = str(Config.get_runtime('RAZORPAY_KEY_SECRET', '')).strip()
            resp = requests.post(
                'https://api.razorpay.com/v1/orders',
                auth=(key_id, key_sec),
                json={'amount': amount_paise, 'currency': 'INR', 'receipt': f'cl_{user_id}_{int(time.time())}'},
                timeout=15,
            )
            resp.raise_for_status()
            rzp_order = resp.json()
            order_id = rzp_order['id']
            mode = 'live_razorpay'
        else:
            order_id = f'order_sandbox_{uuid.uuid4().hex[:14]}'
            key_id = ''
            mode = 'sandbox_unconfigured'

        pay = Payment(
            user_id=user_id,
            provider='razorpay',
            order_id=order_id,
            amount_paise=amount_paise,
            currency='INR',
            purpose=f'plan:{plan_code}',
            promo_code=applied_promo,
            status='created',
        )
        db.session.add(pay)
        db.session.commit()

        return {
            'order_id': order_id,
            'amount_paise': amount_paise,
            'currency': 'INR',
            'plan_code': plan_code,
            'razorpay_key_id': key_id,
            'mode': mode,
            'promo_applied': applied_promo,
        }

    @classmethod
    def verify_payment_signature(cls, order_id: str, payment_id: str, signature: str, user_id: int) -> Dict[str, Any]:
        pay = Payment.query.filter_by(order_id=order_id, user_id=user_id).first()
        if not pay:
            raise ValueError('Payment order not found.')

        key_sec = str(Config.get_runtime('RAZORPAY_KEY_SECRET', '')).strip()
        if not key_sec:
            raise ValueError('Razorpay key secret is not configured; cannot verify live payment signatures.')

        msg = f'{order_id}|{payment_id}'.encode('utf-8')
        expected_sig = hmac.new(key_sec.encode('utf-8'), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, signature or ''):
            pay.status = 'failed'
            db.session.commit()
            raise PermissionError('Invalid payment signature.')

        return cls._finalize_verified_payment(pay, payment_id)

    @classmethod
    def handle_webhook(cls, raw_body: bytes, signature_header: str) -> Dict[str, Any]:
        webhook_sec = str(Config.get_runtime('RAZORPAY_WEBHOOK_SECRET', '')).strip()
        if not webhook_sec:
            raise PermissionError('RAZORPAY_WEBHOOK_SECRET not configured.')
        expected = hmac.new(webhook_sec.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature_header or ''):
            raise PermissionError('Invalid webhook signature.')

        import json
        payload = json.loads(raw_body.decode('utf-8'))
        event = payload.get('event')
        entity = ((payload.get('payload') or {}).get('payment') or {}).get('entity') or {}
        order_id = entity.get('order_id')
        payment_id = entity.get('id')

        if event in ('payment.captured', 'order.paid') and order_id:
            pay = Payment.query.filter_by(order_id=order_id).first()
            if pay and pay.status != 'verified':
                cls._finalize_verified_payment(pay, payment_id or f'wh_{uuid.uuid4().hex[:10]}')
        elif event == 'payment.failed' and order_id:
            pay = Payment.query.filter_by(order_id=order_id).first()
            if pay:
                pay.status = 'failed'
                db.session.commit()
        return {'received': True, 'event': event}

    @classmethod
    def _finalize_verified_payment(cls, pay: Payment, payment_id: str) -> Dict[str, Any]:
        pay.payment_id = payment_id
        pay.status = 'verified'
        pay.invoice_number = pay.invoice_number or f'CL-INV-{pay.id}-{int(time.time())}'

        plan_code = pay.purpose.split(':', 1)[-1] if ':' in pay.purpose else 'pro'
        plan_meta = DEFAULT_PLANS.get(plan_code, DEFAULT_PLANS['pro'])
        now = datetime.now(timezone.utc)

        sub = Subscription(
            user_id=pay.user_id,
            plan_code=plan_code,
            status='active',
            provider='razorpay',
            amount_inr=pay.amount_paise // 100,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        db.session.add(sub)
        db.session.flush()
        pay.subscription_id = sub.id

        user = db.session.get(User, pay.user_id)
        if user:
            user.plan_tier = plan_code
            credits_grant = int(plan_meta.get('credits', 250))
            user.ai_credits = (user.ai_credits or 0) + credits_grant
            db.session.add(CreditTransaction(
                user_id=user.id,
                delta=credits_grant,
                balance_after=user.ai_credits,
                reason=f'Subscription upgrade ({plan_code})',
                reference_id=pay.invoice_number,
            ))

        db.session.commit()
        return {'verified': True, 'invoice_number': pay.invoice_number, 'plan_code': plan_code}

    @classmethod
    def cancel_subscription(cls, user_id: int) -> Dict[str, Any]:
        sub = Subscription.query.filter_by(user_id=user_id, status='active').order_by(Subscription.created_at.desc()).first()
        if not sub:
            raise ValueError('No active subscription found.')
        sub.status = 'cancelled'
        sub.cancelled_at = datetime.now(timezone.utc)
        user = db.session.get(User, user_id)
        if user:
            user.plan_tier = 'free'
        db.session.commit()
        return {'cancelled': True, 'subscription_id': sub.id}
