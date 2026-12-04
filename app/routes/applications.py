import csv
import io
from datetime import datetime, timezone
from flask import Blueprint, Response, jsonify, request, session

from ..models import (
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    KANBAN_COLUMNS,
    db,
)
from ..services.autopilot_engine import AutopilotEngine

applications_bp = Blueprint('applications', __name__, url_prefix='/api/applications')


@applications_bp.route('', methods=['GET'])
def list_applications():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    q = Application.query.filter_by(user_id=uid)
    col = request.args.get('column')
    state = request.args.get('state')
    search = (request.args.get('q') or '').strip()
    if col in KANBAN_COLUMNS:
        q = q.filter_by(kanban_column=col)
    if state:
        q = q.filter_by(state=state)
    if search:
        q = q.filter((Application.job_title.ilike(f'%{search}%')) | (Application.company_name.ilike(f'%{search}%')))
    apps = q.order_by(Application.updated_at.desc()).all()
    return jsonify({'applications': [a.to_dict() for a in apps], 'columns': list(KANBAN_COLUMNS)})


@applications_bp.route('', methods=['POST'])
def create_manual_application():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    title = (data.get('job_title') or '').strip()
    company = (data.get('company_name') or '').strip()
    if not title or not company:
        return jsonify({'error': 'job_title and company_name are required.'}), 400

    url = (data.get('job_url') or f'manual://{company}/{title}').strip()
    idem = AutopilotEngine.compute_idempotency_key(uid, data.get('job_id'), url)
    if Application.query.filter_by(idempotency_key=idem).first():
        return jsonify({'error': 'This application is already tracked.'}), 409

    col = data.get('kanban_column') if data.get('kanban_column') in KANBAN_COLUMNS else 'Saved'
    state = 'submitted' if col == 'Applied' else 'preparing'
    app_obj = Application(
        user_id=uid,
        job_id=data.get('job_id'),
        job_title=title,
        company_name=company,
        job_url=url,
        mode='manual',
        state=state,
        kanban_column=col,
        notes=data.get('notes'),
        recruiter_contact=data.get('recruiter_contact'),
        idempotency_key=idem,
        submitted_at=datetime.now(timezone.utc) if col == 'Applied' else None,
    )
    db.session.add(app_obj)
    db.session.commit()
    return jsonify({'success': True, 'application': app_obj.to_dict()}), 201


@applications_bp.route('/<int:app_id>', methods=['GET'])
def get_application_detail(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    app_obj = Application.query.filter_by(id=app_id, user_id=uid).first()
    if not app_obj:
        return jsonify({'error': 'Application not found.'}), 404
    events = [{'from_state': e.from_state, 'to_state': e.to_state, 'actor': e.actor, 'message': e.message, 'created_at': e.created_at.isoformat()} for e in app_obj.events]
    answers = [{'id': a.id, 'question_key': a.question_key, 'question_text': a.question_text, 'answer_text': a.answer_text, 'requires_human_input': a.requires_human_input} for a in app_obj.answers]
    docs = [{'id': d.id, 'doc_type': d.doc_type, 'title': d.title, 'content_text': d.content_text, 'content_json': d.content_json} for d in app_obj.documents]
    return jsonify({'application': app_obj.to_dict(), 'events': events, 'answers': answers, 'documents': docs})


@applications_bp.route('/<int:app_id>', methods=['PUT'])
def update_application(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    app_obj = Application.query.filter_by(id=app_id, user_id=uid).first()
    if not app_obj:
        return jsonify({'error': 'Application not found.'}), 404
    data = request.get_json(silent=True) or {}
    if data.get('kanban_column') in KANBAN_COLUMNS:
        app_obj.kanban_column = data['kanban_column']
        col_to_state = {
            'Saved': 'matched', 'Preparing': 'preparing', 'Applied': 'submitted',
            'Interview': 'interview_scheduled', 'Offer': 'offer_received',
            'Rejected': 'rejected', 'Accepted': 'accepted',
        }
        AutopilotEngine.transition_state(app_obj, col_to_state[data['kanban_column']], actor='user', message=f"Moved to {data['kanban_column']}")
    if 'notes' in data:
        app_obj.notes = data['notes']
    if 'recruiter_contact' in data:
        app_obj.recruiter_contact = data['recruiter_contact']
    if 'offer_details' in data:
        app_obj.offer_details_json = data['offer_details']
    if data.get('interview_at'):
        app_obj.interview_at = datetime.fromisoformat(data['interview_at'].replace('Z', '+00:00'))
    if data.get('follow_up_at'):
        app_obj.follow_up_at = datetime.fromisoformat(data['follow_up_at'].replace('Z', '+00:00'))
    db.session.commit()
    return jsonify({'success': True, 'application': app_obj.to_dict()})


@applications_bp.route('/<int:app_id>', methods=['DELETE'])
def delete_application(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    app_obj = Application.query.filter_by(id=app_id, user_id=uid).first()
    if not app_obj:
        return jsonify({'error': 'Application not found.'}), 404
    db.session.delete(app_obj)
    db.session.commit()
    return jsonify({'success': True})


@applications_bp.route('/prepare', methods=['POST'])
def prepare_application():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    from ..models import Job
    job = db.session.get(Job, data['job_id']) if data.get('job_id') else None
    res = AutopilotEngine.prepare_application(
        user_id=uid,
        job=job,
        job_title=data.get('job_title'),
        company_name=data.get('company_name'),
        job_url=data.get('job_url'),
        job_description=data.get('job_description'),
        mode=data.get('mode', 'smart'),
        resume_id=data.get('resume_id'),
        provided_answers=data.get('answers'),
    )
    return jsonify({'success': True, **res}), 200 if res.get('duplicate') else 201


@applications_bp.route('/<int:app_id>/answers', methods=['POST'])
def save_application_answers(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    app_obj = Application.query.filter_by(id=app_id, user_id=uid).first()
    if not app_obj:
        return jsonify({'error': 'Application not found.'}), 404
    data = request.get_json(silent=True) or {}
    answers_in = data.get('answers', {})
    for ans in ApplicationAnswer.query.filter_by(application_id=app_obj.id).all():
        if ans.question_key in answers_in and str(answers_in[ans.question_key]).strip():
            ans.answer_text = str(answers_in[ans.question_key]).strip()
            ans.source = 'user_input'
            ans.requires_human_input = False
    db.session.commit()
    remaining = ApplicationAnswer.query.filter_by(application_id=app_obj.id, answer_text=None).count()
    if remaining == 0 and app_obj.state == 'awaiting_information':
        AutopilotEngine.transition_state(app_obj, 'awaiting_approval', actor='user', message='All requested information confirmed.')
    return jsonify({'success': True, 'remaining_missing': remaining, 'application': app_obj.to_dict()})


@applications_bp.route('/<int:app_id>/approve', methods=['POST'])
def approve_application(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    app_obj = Application.query.filter_by(id=app_id, user_id=uid).first()
    if not app_obj:
        return jsonify({'error': 'Application not found.'}), 404
    approval = ApplicationApproval.query.filter_by(application_id=app_id, user_id=uid).first()
    if not approval:
        approval = ApplicationApproval(application_id=app_id, user_id=uid)
        db.session.add(approval)
    approval.status = 'approved'
    approval.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    res = AutopilotEngine.submit_application(app_id, uid, approved_by_user=True)
    return jsonify({'success': True, **res})


@applications_bp.route('/<int:app_id>/submit', methods=['POST'])
def submit_application(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    try:
        res = AutopilotEngine.submit_application(app_id, uid, approved_by_user=True)
        return jsonify({'success': True, **res})
    except (ValueError, PermissionError) as e:
        return jsonify({'error': str(e)}), 400


@applications_bp.route('/export.csv', methods=['GET'])
def export_csv():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    apps = Application.query.filter_by(user_id=uid).order_by(Application.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['ID', 'Job Title', 'Company', 'Mode', 'State', 'Kanban', 'Compatibility', 'Submitted At', 'URL', 'Notes'])
    for a in apps:
        writer.writerow([
            a.id, a.job_title, a.company_name, a.mode, a.state, a.kanban_column,
            a.compatibility_score or '', a.submitted_at.isoformat() if a.submitted_at else '',
            a.job_url or '', a.notes or '',
        ])
    return Response(
        buf.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=careerlense_applications.csv'},
    )


@applications_bp.route('/analytics', methods=['GET'])
def application_analytics():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    apps = Application.query.filter_by(user_id=uid).all()
    total = len(apps)
    submitted = sum(1 for a in apps if a.state in ('submitted', 'interview_scheduled', 'offer_received', 'accepted', 'rejected'))
    pending = sum(1 for a in apps if a.state in ('discovered', 'matched', 'preparing', 'awaiting_information', 'awaiting_approval', 'queued', 'manual_action_required'))
    interviews = sum(1 for a in apps if a.state == 'interview_scheduled' or a.kanban_column == 'Interview')
    offers = sum(1 for a in apps if a.state in ('offer_received', 'accepted') or a.kanban_column in ('Offer', 'Accepted'))
    responses = interviews + offers + sum(1 for a in apps if a.state == 'rejected')

    by_role = {}
    by_company = {}
    for a in apps:
        by_role[a.job_title] = by_role.get(a.job_title, 0) + 1
        by_company[a.company_name] = by_company.get(a.company_name, 0) + 1

    return jsonify({
        'total_applications': total,
        'submitted_applications': submitted,
        'pending_applications': pending,
        'interview_invitations': interviews,
        'offers_received': offers,
        'response_rate_pct': round((responses / submitted) * 100, 1) if submitted else 0.0,
        'interview_conversion_pct': round((interviews / submitted) * 100, 1) if submitted else 0.0,
        'by_role': by_role,
        'by_company': by_company,
    })
