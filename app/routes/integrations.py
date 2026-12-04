import secrets
from flask import Blueprint, jsonify, redirect, request, session, url_for
import requests

from ..config import Config
from ..models import Integration, Notification, NotificationPreference, Referral, db
from ..services.gmail_service import GmailService
from ..services.job_ingestion import JobIngestionService
from ..utils.security import is_safe_public_url

integrations_bp = Blueprint('integrations', __name__, url_prefix='/api')


@integrations_bp.route('/integrations/status', methods=['GET'])
def integrations_status():
    uid = session.get('user_id')
    gmail = GmailService.get_status(uid) if uid else {'configured': GmailService.is_configured(), 'connected': False}
    nimblux_url = Config.get_runtime('NIMBLUX_API_URL', 'https://www.nimblux.xyz')
    nimblux_key = bool(str(Config.get_runtime('NIMBLUX_API_KEY', '')).strip())
    github_cfg = bool(str(Config.get_runtime('GITHUB_CLIENT_ID', '')).strip())
    return jsonify({
        'gmail': gmail,
        'github_oauth': {'configured': github_cfg},
        'nimblux': {'url': nimblux_url, 'api_key_configured': nimblux_key, 'independent_mode': True},
    })


@integrations_bp.route('/integrations/gmail/connect', methods=['GET'])
def gmail_connect():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    if not GmailService.is_configured():
        return jsonify({'configured': False, 'error': 'Gmail OAuth requires GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET.'}), 503
    state = secrets.token_urlsafe(24)
    session['gmail_oauth_state'] = state
    cb = url_for('integrations.gmail_callback', _external=True)
    return redirect(GmailService.get_auth_url(cb, state))


@integrations_bp.route('/integrations/gmail/callback', methods=['GET'])
def gmail_callback():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    code = request.args.get('code')
    state = request.args.get('state')
    if not code or state != session.pop('gmail_oauth_state', None):
        return jsonify({'error': 'Invalid Gmail OAuth state.'}), 400
    cb = url_for('integrations.gmail_callback', _external=True)
    GmailService.exchange_code(uid, code, cb)
    return redirect('/integrations?gmail=connected')


@integrations_bp.route('/integrations/gmail/disconnect', methods=['POST'])
def gmail_disconnect():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    GmailService.disconnect(uid)
    return jsonify({'success': True, 'connected': False})


@integrations_bp.route('/integrations/gmail/draft', methods=['POST'])
def gmail_draft_or_send():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    to_email = (data.get('to_email') or '').strip()
    subject = (data.get('subject') or '').strip()
    body = (data.get('body') or '').strip()
    if not to_email or not subject or not body:
        return jsonify({'error': 'to_email, subject, and body are required.'}), 400
    try:
        res = GmailService.create_or_send_email(
            user_id=uid,
            to_email=to_email,
            subject=subject,
            body=body,
            send_immediately=bool(data.get('send_immediately', False)),
            confirmed_by_user=bool(data.get('confirmed_by_user', False)),
        )
        return jsonify(res)
    except (ValueError, PermissionError) as e:
        return jsonify({'error': str(e)}), 400


@integrations_bp.route('/integrations/nimblux/sync', methods=['POST'])
def sync_nimblux_opportunities():
    api_url = str(Config.get_runtime('NIMBLUX_API_URL', 'https://www.nimblux.xyz')).rstrip('/')
    api_key = str(Config.get_runtime('NIMBLUX_API_KEY', '')).strip()
    if not api_key:
        return jsonify({
            'configured': False,
            'message': 'NIMBLUX_API_KEY is not configured. Both CareerLense and NIMBLUX continue operating independently.',
        }), 200
    feed_url = f'{api_url}/api/opportunities'
    ok, err = is_safe_public_url(feed_url)
    if not ok:
        return jsonify({'error': f'Blocked NIMBLUX URL: {err}'}), 400
    try:
        resp = requests.get(feed_url, headers={'Authorization': f'Bearer {api_key}'}, timeout=12)
        resp.raise_for_status()
        items = resp.json().get('opportunities', [])
        imported = 0
        for item in items[:50]:
            _, is_new = JobIngestionService.upsert_job({
                **item,
                'source_provenance': 'nimblux',
            })
            if is_new:
                imported += 1
        return jsonify({'success': True, 'imported': imported})
    except Exception as e:
        return jsonify({'error': f'NIMBLUX sync unavailable: {str(e)}'}), 502


# --- Notifications APIs ---

@integrations_bp.route('/notifications', methods=['GET'])
def list_notifications():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'notifications': [], 'unread_count': 0})
    notifs = Notification.query.filter_by(user_id=uid).order_by(Notification.created_at.desc()).limit(40).all()
    unread = sum(1 for n in notifs if not n.is_read)
    return jsonify({'notifications': [n.to_dict() for n in notifs], 'unread_count': unread})


@integrations_bp.route('/notifications/read', methods=['POST'])
def mark_notifications_read():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    nid = data.get('notification_id')
    if nid:
        n = Notification.query.filter_by(id=nid, user_id=uid).first()
        if n:
            n.is_read = True
    else:
        Notification.query.filter_by(user_id=uid, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'success': True})


@integrations_bp.route('/notifications/preferences', methods=['GET', 'PUT'])
def notification_preferences():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    pref = NotificationPreference.query.filter_by(user_id=uid).first()
    if not pref:
        pref = NotificationPreference(user_id=uid)
        db.session.add(pref)
        db.session.commit()
    if request.method == 'GET':
        return jsonify({
            'in_app_enabled': pref.in_app_enabled,
            'email_enabled': pref.email_enabled,
            'push_enabled': pref.push_enabled,
            'digest_frequency': pref.digest_frequency,
            'quiet_hours_start': pref.quiet_hours_start,
            'quiet_hours_end': pref.quiet_hours_end,
            'unsubscribed_all': pref.unsubscribed_all,
        })
    data = request.get_json(silent=True) or {}
    for b in ('in_app_enabled', 'email_enabled', 'push_enabled', 'unsubscribed_all'):
        if b in data:
            setattr(pref, b, bool(data[b]))
    for s in ('digest_frequency', 'quiet_hours_start', 'quiet_hours_end'):
        if s in data:
            setattr(pref, s, data[s])
    if 'push_subscription' in data:
        pref.push_subscription_json = data['push_subscription']
    db.session.commit()
    return jsonify({'success': True})
