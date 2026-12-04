from datetime import datetime, timezone
from functools import wraps
from flask import Blueprint, jsonify, request, session

from ..models import (
    AIUsageLog,
    Application,
    AuditLog,
    BackgroundJob,
    BlogPost,
    EmployerAccount,
    FeatureFlag,
    Job,
    JobReport,
    JobSource,
    Payment,
    PlatformSetting,
    Referral,
    Resume,
    Subscription,
    SupportTicket,
    User,
    db,
)
from ..utils.helpers import slugify
from ..workers import enqueue_job, process_pending_jobs

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')


def require_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        uid = session.get('user_id')
        if not uid:
            return jsonify({'error': 'Authentication required.'}), 401
        user = db.session.get(User, uid)
        if not user or user.role not in ('admin', 'moderator'):
            return jsonify({'error': 'Forbidden: Admin or Moderator privileges required.'}), 403
        return fn(*args, **kwargs)
    return wrapper


def _log_admin(action: str, resource_type: str, resource_id: str, details: dict | None = None):
    db.session.add(AuditLog(
        actor_user_id=session.get('user_id'),
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        details_json=details or {},
        ip_address=request.remote_addr,
    ))


@admin_bp.route('/analytics', methods=['GET'])
@require_admin
def analytics():
    total_users = User.query.count()
    total_resumes = Resume.query.count()
    active_jobs = Job.query.filter_by(status='active').count()
    total_apps = Application.query.count()
    submitted_apps = Application.query.filter_by(state='submitted').count()
    failed_apps = Application.query.filter_by(state='failed').count()
    interviews = Application.query.filter_by(state='interview_scheduled').count()
    paid_subs = Subscription.query.filter(Subscription.status == 'active', Subscription.plan_code != 'free').count()
    revenue_paise = db.session.query(db.func.coalesce(db.func.sum(Payment.amount_paise), 0)).filter(Payment.status == 'verified').scalar() or 0
    ai_tokens = db.session.query(db.func.coalesce(db.func.sum(AIUsageLog.tokens_estimated), 0)).scalar() or 0
    ai_cost = db.session.query(db.func.coalesce(db.func.sum(AIUsageLog.cost_usd_estimated), 0.0)).scalar() or 0.0
    flagged_jobs = Job.query.filter_by(is_flagged=True).count()
    pending_reports = JobReport.query.filter_by(status='pending').count()
    queued_jobs = BackgroundJob.query.filter_by(status='queued').count()
    dead_jobs = BackgroundJob.query.filter_by(status='dead').count()

    return jsonify({
        'users': {'total': total_users},
        'resumes': {'saved_total': total_resumes},
        'jobs': {'active': active_jobs, 'flagged': flagged_jobs, 'pending_reports': pending_reports},
        'applications': {'total': total_apps, 'submitted': submitted_apps, 'failed': failed_apps, 'interviews': interviews},
        'billing': {'paid_subscriptions': paid_subs, 'revenue_inr': round(revenue_paise / 100.0, 2)},
        'ai': {'total_tokens_estimated': int(ai_tokens), 'estimated_cost_usd': round(float(ai_cost), 4)},
        'workers': {'queued': queued_jobs, 'dead_letter': dead_jobs},
    })


@admin_bp.route('/users', methods=['GET'])
@require_admin
def list_users():
    # Least privilege: never expose private resume raw_text/files in user overview
    users = User.query.order_by(User.created_at.desc()).limit(100).all()
    return jsonify({'users': [u.to_dict() for u in users]})


@admin_bp.route('/users/<int:user_id>/role', methods=['PUT'])
@require_admin
def update_user_role(user_id: int):
    actor = db.session.get(User, session['user_id'])
    if actor.role != 'admin':
        return jsonify({'error': 'Only super-admins may modify roles.'}), 403
    target = db.session.get(User, user_id)
    if not target:
        return jsonify({'error': 'User not found.'}), 404
    data = request.get_json(silent=True) or {}
    role = data.get('role')
    if role not in ('user', 'employer', 'college_admin', 'moderator', 'admin'):
        return jsonify({'error': 'Invalid role.'}), 400
    target.role = role
    if 'is_active' in data:
        target.is_active = bool(data['is_active'])
    _log_admin('update_user_role', 'user', str(user_id), {'role': role})
    db.session.commit()
    return jsonify({'success': True, 'user': target.to_dict()})


@admin_bp.route('/job-sources', methods=['GET', 'POST'])
@require_admin
def manage_job_sources():
    if request.method == 'GET':
        return jsonify({'sources': [s.to_dict() for s in JobSource.query.all()]})
    data = request.get_json(silent=True) or {}
    src = JobSource(
        name=data.get('name', 'Feed'),
        source_type=data.get('source_type', 'greenhouse'),
        base_url=data.get('base_url'),
        config_json=data.get('config') or {},
    )
    db.session.add(src)
    _log_admin('create_job_source', 'job_source', src.name)
    db.session.commit()
    return jsonify({'success': True, 'source': src.to_dict()}), 201


@admin_bp.route('/job-sources/<int:source_id>/sync', methods=['POST'])
@require_admin
def trigger_source_sync(source_id: int):
    job = enqueue_job('sync_job_source', {'source_id': source_id})
    _log_admin('trigger_job_sync', 'job_source', str(source_id))
    db.session.commit()
    return jsonify({'success': True, 'background_job_id': job.id})


@admin_bp.route('/moderation/reports', methods=['GET'])
@require_admin
def list_job_reports():
    reports = JobReport.query.order_by(JobReport.created_at.desc()).limit(50).all()
    return jsonify({
        'reports': [
            {
                'id': r.id,
                'job_id': r.job_id,
                'reason': r.reason,
                'details': r.details,
                'status': r.status,
                'created_at': r.created_at.isoformat(),
            }
            for r in reports
        ]
    })


@admin_bp.route('/moderation/reports/<int:report_id>', methods=['PUT'])
@require_admin
def resolve_job_report(report_id: int):
    rep = db.session.get(JobReport, report_id)
    if not rep:
        return jsonify({'error': 'Report not found.'}), 404
    data = request.get_json(silent=True) or {}
    action = data.get('action', 'dismissed')  # dismissed | remove_job
    rep.status = 'action_taken' if action == 'remove_job' else 'dismissed'
    rep.reviewed_by = session.get('user_id')
    if action == 'remove_job':
        job = db.session.get(Job, rep.job_id)
        if job:
            job.status = 'removed'
    _log_admin('resolve_job_report', 'job_report', str(report_id), {'action': action})
    db.session.commit()
    return jsonify({'success': True})


@admin_bp.route('/employers/<int:employer_id>/verify', methods=['PUT'])
@require_admin
def verify_employer(employer_id: int):
    emp = db.session.get(EmployerAccount, employer_id)
    if not emp:
        return jsonify({'error': 'Employer account not found.'}), 404
    data = request.get_json(silent=True) or {}
    status = data.get('status', 'verified')
    emp.verification_status = status
    if status == 'verified':
        Job.query.filter_by(employer_account_id=emp.id).update({'verified_employer': True})
    _log_admin('verify_employer', 'employer', str(employer_id), {'status': status})
    db.session.commit()
    return jsonify({'success': True, 'verification_status': emp.verification_status})


@admin_bp.route('/blog', methods=['GET', 'POST'])
@require_admin
def manage_blog():
    if request.method == 'GET':
        posts = BlogPost.query.order_by(BlogPost.created_at.desc()).all()
        return jsonify({'posts': [p.to_dict() for p in posts]})
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    content_html = (data.get('content_html') or '').strip()
    if not title or not content_html:
        return jsonify({'error': 'Title and content_html are required.'}), 400
    slug = slugify(data.get('slug') or title)
    status = data.get('status', 'draft')
    post = BlogPost(
        slug=slug,
        title=title,
        excerpt=data.get('excerpt'),
        content_html=content_html,
        category=data.get('category', 'Career Roadmaps'),
        tags_json=data.get('tags') or [],
        author_name=data.get('author_name', 'CareerLense Editorial'),
        seo_title=data.get('seo_title'),
        seo_description=data.get('seo_description'),
        status=status,
        published_at=datetime.now(timezone.utc) if status == 'published' else None,
    )
    db.session.add(post)
    _log_admin('create_blog_post', 'blog', slug)
    db.session.commit()
    return jsonify({'success': True, 'post': post.to_dict()}), 201


@admin_bp.route('/feature-flags', methods=['GET', 'PUT'])
@require_admin
def manage_feature_flags():
    if request.method == 'GET':
        flags = FeatureFlag.query.order_by(FeatureFlag.key.asc()).all()
        return jsonify({'flags': [{'key': f.key, 'enabled': f.enabled, 'description': f.description} for f in flags]})
    data = request.get_json(silent=True) or {}
    key = data.get('key')
    flag = db.session.get(FeatureFlag, key)
    if not flag:
        return jsonify({'error': 'Feature flag not found.'}), 404
    flag.enabled = bool(data.get('enabled'))
    _log_admin('toggle_feature_flag', 'feature_flag', key, {'enabled': flag.enabled})
    db.session.commit()
    return jsonify({'success': True, 'key': key, 'enabled': flag.enabled})


@admin_bp.route('/workers/run', methods=['POST'])
@require_admin
def run_workers_once():
    stats = process_pending_jobs(limit=25)
    _log_admin('manual_worker_run', 'worker', 'batch', stats)
    db.session.commit()
    return jsonify({'success': True, **stats})


@admin_bp.route('/audit-logs', methods=['GET'])
@require_admin
def get_audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    return jsonify({'logs': [l.to_dict() for l in logs]})


@admin_bp.route('/support', methods=['GET', 'POST'])
def support_tickets():
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        email = (data.get('email') or '').strip()
        subject = (data.get('subject') or '').strip()
        message = (data.get('message') or '').strip()
        if not email or not subject or not message:
            return jsonify({'error': 'email, subject, and message are required.'}), 400
        t = SupportTicket(user_id=session.get('user_id'), email=email, subject=subject[:200], message=message[:4000])
        db.session.add(t)
        db.session.commit()
        return jsonify({'success': True, 'ticket_id': t.id}), 201

    uid = session.get('user_id')
    user = db.session.get(User, uid) if uid else None
    if not user or user.role not in ('admin', 'moderator'):
        return jsonify({'error': 'Admin privileges required.'}), 403
    tickets = SupportTicket.query.order_by(SupportTicket.created_at.desc()).limit(50).all()
    return jsonify({'tickets': [{'id': t.id, 'email': t.email, 'subject': t.subject, 'status': t.status, 'created_at': t.created_at.isoformat()} for t in tickets]})
