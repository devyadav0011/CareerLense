from flask import Blueprint, jsonify, request, session

from ..models import AutopilotRun, db
from ..services.autopilot_engine import AutopilotEngine
from ..workers import enqueue_job

autopilot_bp = Blueprint('autopilot', __name__, url_prefix='/api/autopilot')


@autopilot_bp.route('', methods=['GET'])
def get_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    cfg = AutopilotEngine.get_or_create_settings(uid)
    runs = AutopilotRun.query.filter_by(user_id=uid).order_by(AutopilotRun.started_at.desc()).limit(10).all()
    return jsonify({
        'settings': cfg.to_dict(),
        'recent_runs': [
            {
                'id': r.id,
                'status': r.status,
                'discovered': r.discovered_count,
                'matched': r.matched_count,
                'prepared': r.prepared_count,
                'submitted': r.submitted_count,
                'manual_required': r.manual_required_count,
                'started_at': r.started_at.isoformat() if r.started_at else None,
            }
            for r in runs
        ],
    })


@autopilot_bp.route('', methods=['PUT'])
def update_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    cfg = AutopilotEngine.get_or_create_settings(uid)

    if 'mode' in data and data['mode'] in ('manual', 'smart', 'autopilot'):
        cfg.mode = data['mode']
    if 'target_roles' in data:
        cfg.target_roles_json = data['target_roles']
    if 'employment_types' in data:
        cfg.employment_types_json = data['employment_types']
    if 'min_compatibility_score' in data:
        cfg.min_compatibility_score = max(40, min(95, int(data['min_compatibility_score'])))
    if 'min_salary_or_stipend' in data:
        cfg.min_salary_or_stipend = data['min_salary_or_stipend']
    if 'paid_only' in data:
        cfg.paid_only = bool(data['paid_only'])
    if 'preferred_locations' in data:
        cfg.preferred_locations_json = data['preferred_locations']
    if 'remote_only' in data:
        cfg.remote_only = bool(data['remote_only'])
    if 'max_per_day' in data:
        cfg.max_per_day = max(1, min(25, int(data['max_per_day'])))
    if 'max_per_week' in data:
        cfg.max_per_week = max(1, min(100, int(data['max_per_week'])))
    if 'allowed_industries' in data:
        cfg.allowed_industries_json = data['allowed_industries']
    if 'excluded_companies' in data:
        cfg.excluded_companies_json = data['excluded_companies']
    if 'excluded_titles' in data:
        cfg.excluded_titles_json = data['excluded_titles']
    if 'tailor_resume' in data:
        cfg.tailor_resume = bool(data['tailor_resume'])
    if 'include_cover_letter' in data:
        cfg.include_cover_letter = bool(data['include_cover_letter'])
    if 'require_approval' in data:
        cfg.require_approval = bool(data['require_approval'])
    if 'notify_on_events' in data:
        cfg.notify_on_events = bool(data['notify_on_events'])

    db.session.commit()
    return jsonify({'success': True, 'settings': cfg.to_dict()})


@autopilot_bp.route('/start', methods=['POST'])
def start_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    try:
        cfg = AutopilotEngine.opt_in_and_start(uid, confirm_opt_in=bool(data.get('confirm_opt_in', False)))
        return jsonify({'success': True, 'settings': cfg.to_dict()})
    except ValueError as ve:
        return jsonify({'error': str(ve), 'requires_opt_in': True}), 400


@autopilot_bp.route('/pause', methods=['POST'])
def pause_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    cfg = AutopilotEngine.pause_or_stop(uid, action='pause')
    return jsonify({'success': True, 'settings': cfg.to_dict()})


@autopilot_bp.route('/stop', methods=['POST'])
def stop_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    cfg = AutopilotEngine.pause_or_stop(uid, action='stop')
    return jsonify({'success': True, 'settings': cfg.to_dict()})


@autopilot_bp.route('/revoke', methods=['POST'])
def revoke_autopilot():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    cfg = AutopilotEngine.pause_or_stop(uid, action='revoke')
    return jsonify({'success': True, 'settings': cfg.to_dict(), 'message': 'Autopilot authorization revoked immediately.'})


@autopilot_bp.route('/run', methods=['POST'])
def run_autopilot_now():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    if data.get('async'):
        job = enqueue_job('run_autopilot_user', {'user_id': uid})
        return jsonify({'success': True, 'queued_job_id': job.id})
    try:
        res = AutopilotEngine.run_autopilot_cycle(uid)
        return jsonify({'success': True, **res})
    except PermissionError as pe:
        return jsonify({'error': str(pe)}), 403
