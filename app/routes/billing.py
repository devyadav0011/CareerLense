from flask import Blueprint, jsonify, request, session

from ..models import CreditTransaction, Payment, Referral, Subscription, User, db
from ..services.payment_service import PaymentService

billing_bp = Blueprint('billing', __name__, url_prefix='/api')


@billing_bp.route('/subscriptions/plans', methods=['GET'])
def list_plans():
    return jsonify({
        'plans': PaymentService.get_plans(),
        'razorpay_configured': PaymentService.is_razorpay_configured(),
    })


@billing_bp.route('/subscriptions/status', methods=['GET'])
def subscription_status():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    subs = Subscription.query.filter_by(user_id=uid).order_by(Subscription.created_at.desc()).limit(5).all()
    payments = Payment.query.filter_by(user_id=uid).order_by(Payment.created_at.desc()).limit(10).all()
    ledger = CreditTransaction.query.filter_by(user_id=uid).order_by(CreditTransaction.created_at.desc()).limit(20).all()
    return jsonify({
        'plan_tier': user.plan_tier,
        'ai_credits': user.ai_credits,
        'subscriptions': [
            {'id': s.id, 'plan_code': s.plan_code, 'status': s.status, 'amount_inr': s.amount_inr, 'created_at': s.created_at.isoformat()}
            for s in subs
        ],
        'invoices': [
            {'order_id': p.order_id, 'payment_id': p.payment_id, 'amount_inr': p.amount_paise // 100, 'status': p.status, 'invoice_number': p.invoice_number, 'created_at': p.created_at.isoformat()}
            for p in payments
        ],
        'credit_ledger': [
            {'delta': c.delta, 'balance_after': c.balance_after, 'reason': c.reason, 'created_at': c.created_at.isoformat()}
            for c in ledger
        ],
    })


@billing_bp.route('/payments/checkout', methods=['POST'])
def create_checkout():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    plan_code = (data.get('plan_code') or 'pro').strip().lower()
    promo_code = data.get('promo_code')
    try:
        res = PaymentService.create_checkout_order(uid, plan_code, promo_code=promo_code)
        return jsonify({'success': True, **res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@billing_bp.route('/payments/verify', methods=['POST'])
def verify_payment():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    try:
        res = PaymentService.verify_payment_signature(
            order_id=data.get('razorpay_order_id', ''),
            payment_id=data.get('razorpay_payment_id', ''),
            signature=data.get('razorpay_signature', ''),
            user_id=uid,
        )
        return jsonify({'success': True, **res})
    except (ValueError, PermissionError) as e:
        return jsonify({'error': str(e)}), 400


@billing_bp.route('/subscriptions/cancel', methods=['POST'])
def cancel_subscription():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    try:
        res = PaymentService.cancel_subscription(uid)
        return jsonify({'success': True, **res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@billing_bp.route('/webhooks/razorpay', methods=['POST'])
def razorpay_webhook():
    sig = request.headers.get('X-Razorpay-Signature', '')
    try:
        res = PaymentService.handle_webhook(request.get_data(), sig)
        return jsonify(res)
    except PermissionError as pe:
        return jsonify({'error': str(pe)}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@billing_bp.route('/referrals', methods=['GET'])
def my_referrals():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    refs = Referral.query.filter_by(referrer_user_id=uid).order_by(Referral.created_at.desc()).all()
    code = user.username or f'cl-{user.id}'
    return jsonify({
        'referral_code': code,
        'referral_link': f'https://careerlense.xyz/register?ref={code}',
        'total_invites': len(refs),
        'verified_invites': sum(1 for r in refs if r.status in ('verified', 'rewarded')),
        'credits_earned': sum(r.reward_credits for r in refs),
        'referrals': [{'status': r.status, 'reward_credits': r.reward_credits, 'campaign': r.campaign, 'created_at': r.created_at.isoformat()} for r in refs],
    })
