from flask import Blueprint, jsonify
from sqlalchemy import text

from ..config import Config
from ..models import NewsletterSubscriber, db
from ..services.ai_orchestrator import AIOrchestrator
from ..utils.security import validate_email
from flask import request

health_bp = Blueprint('health', __name__, url_prefix='/api')


@health_bp.route('/health', methods=['GET'])
def health_check():
    db_ok = True
    try:
        db.session.execute(text('SELECT 1'))
    except Exception:
        db_ok = False
    return jsonify({
        'status': 'healthy' if db_ok else 'degraded',
        'service': 'CareerLense AI 2.0',
        'database': 'ok' if db_ok else 'error',
        'ai_provider': AIOrchestrator.active_provider_name(),
        'config_warnings': Config.validate(),
    }), 200 if db_ok else 503


@health_bp.route('/newsletter/subscribe', methods=['POST'])
def subscribe_newsletter():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    if not validate_email(email):
        return jsonify({'error': 'Please enter a valid email address.'}), 400
    existing = NewsletterSubscriber.query.filter_by(email=email).first()
    if not existing:
        db.session.add(NewsletterSubscriber(email=email))
        db.session.commit()
    return jsonify({'success': True, 'message': 'Subscribed to CareerLense career insights!'})
