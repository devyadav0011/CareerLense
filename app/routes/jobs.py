from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify, request, session

from ..models import (
    Company,
    CompanyFollow,
    Job,
    JobAlert,
    JobMatch,
    JobReport,
    JobSource,
    Resume,
    SavedJob,
    UserPreference,
    UserProfile,
    db,
)
from ..services.company_research import CompanyResearchService
from ..services.job_ingestion import JobIngestionService, compute_text_embedding, cosine_similarity
from ..services.job_matcher import JobMatcher
from ..utils.session_store import SessionStore

jobs_bp = Blueprint('jobs', __name__, url_prefix='/api/jobs')


def _get_active_resume_dict(uid: int | None):
    curr = SessionStore.get_current_resume()
    if curr and curr.get('structured_data'):
        return curr['structured_data']
    if uid:
        r = Resume.query.filter_by(user_id=uid).order_by(Resume.is_primary.desc(), Resume.updated_at.desc()).first()
        if r and r.structured_data:
            return r.structured_data
    return None


@jobs_bp.route('', methods=['GET'])
@jobs_bp.route('/search', methods=['GET'])
def search_jobs():
    q_text = (request.args.get('q') or '').strip()
    title_f = (request.args.get('title') or '').strip()
    company_f = (request.args.get('company') or '').strip()
    skills_f = [s.strip().lower() for s in (request.args.get('skills') or '').split(',') if s.strip()]
    industry_f = (request.args.get('industry') or '').strip()
    city_f = (request.args.get('city') or '').strip()
    country_f = (request.args.get('country') or '').strip()
    work_mode_f = (request.args.get('work_mode') or '').strip().lower()
    category_f = (request.args.get('category') or '').strip().lower()
    salary_min = request.args.get('salary_min', type=int)
    stipend_min = request.args.get('stipend_min', type=int)
    posted_days = request.args.get('posted_days', type=int)
    verified = request.args.get('verified')
    freshers = request.args.get('freshers')
    visa = request.args.get('visa')
    direct_apply = request.args.get('direct_apply')
    paid_only = request.args.get('paid_only')
    page = max(1, request.args.get('page', 1, type=int))
    per_page = min(50, max(1, request.args.get('per_page', 15, type=int)))

    query = Job.query.filter_by(status='active')
    if title_f:
        query = query.filter(Job.title.ilike(f'%{title_f}%'))
    if company_f:
        query = query.filter(Job.company_name.ilike(f'%{company_f}%'))
    if industry_f:
        query = query.filter(Job.industry.ilike(f'%{industry_f}%'))
    if city_f:
        query = query.filter(Job.city.ilike(f'%{city_f}%'))
    if country_f:
        query = query.filter(Job.country.ilike(f'%{country_f}%'))
    if work_mode_f in ('remote', 'hybrid', 'onsite'):
        query = query.filter(Job.work_mode == work_mode_f)
    if category_f:
        if category_f == 'internship':
            query = query.filter(Job.category.in_(['internship', 'paid_internship']))
        else:
            query = query.filter(Job.category == category_f)
    if salary_min is not None:
        query = query.filter((Job.salary_max >= salary_min) | (Job.salary_min >= salary_min))
    if stipend_min is not None:
        query = query.filter(Job.stipend_amount >= stipend_min)
    if posted_days is not None and posted_days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=posted_days)
        query = query.filter(Job.posted_at >= cutoff)
    if verified in ('1', 'true', 'yes'):
        query = query.filter(Job.verified_employer.is_(True))
    if freshers in ('1', 'true', 'yes'):
        query = query.filter(Job.freshers_eligible.is_(True))
    if visa in ('1', 'true', 'yes'):
        query = query.filter(Job.visa_sponsorship.is_(True))
    if direct_apply in ('1', 'true', 'yes'):
        query = query.filter(Job.direct_apply_enabled.is_(True))
    if paid_only in ('1', 'true', 'yes'):
        query = query.filter(Job.is_paid.is_(True))

    candidates = query.order_by(Job.posted_at.desc()).limit(250).all()

    # Keyword + Semantic ranking
    q_emb = compute_text_embedding(q_text) if q_text else None
    q_words = [w for w in q_text.lower().split() if len(w) > 1]
    uid = session.get('user_id')
    resume_dict = _get_active_resume_dict(uid)
    profile = UserProfile.query.filter_by(user_id=uid).first() if uid else None
    prefs = UserPreference.query.filter_by(user_id=uid).first() if uid else None

    ranked = []
    for job in candidates:
        jd_dict = job.to_dict()
        job_skills_lower = {s.lower() for s in (job.skills_required_json or [])}
        if skills_f and not all(any(sf in js for js in job_skills_lower) or sf in job.description.lower() for sf in skills_f):
            continue

        score = 0.0
        if q_text:
            hay = f'{job.title} {job.company_name} {job.description} {" ".join(job.skills_required_json or [])}'.lower()
            kw_hits = sum(1 for w in q_words if w in hay)
            sem = cosine_similarity(q_emb, job.embedding_json or compute_text_embedding(hay))
            if kw_hits == 0 and sem < 0.56:
                continue
            score = kw_hits * 10.0 + sem * 50.0
        if resume_dict:
            compat = JobMatcher.match_profile_to_job(
                resume_dict,
                profile.to_dict() if profile else {},
                prefs.to_dict() if prefs else {},
                jd_dict,
            )
            jd_dict['compatibility'] = {
                'overall_score': compat['overall_score'],
                'eligibility_passed': compat['eligibility_passed'],
                'matched_skills': compat['matched_skills'][:6],
                'missing_skills': compat['missing_skills'][:5],
            }
            score += compat['overall_score'] * 0.4
        ranked.append((score, jd_dict))

    if q_text or resume_dict:
        ranked.sort(key=lambda x: x[0], reverse=True)

    total = len(ranked)
    start = (page - 1) * per_page
    items = [x[1] for x in ranked[start:start + per_page]]

    return jsonify({
        'jobs': items,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, (total + per_page - 1) // per_page),
    })


@jobs_bp.route('/<int:job_id>', methods=['GET'])
def get_job_detail(job_id: int):
    job = db.session.get(Job, job_id)
    if not job:
        return jsonify({'error': 'Job not found.'}), 404
    data = job.to_dict()
    uid = session.get('user_id')
    resume_dict = _get_active_resume_dict(uid)
    if resume_dict:
        profile = UserProfile.query.filter_by(user_id=uid).first() if uid else None
        prefs = UserPreference.query.filter_by(user_id=uid).first() if uid else None
        data['compatibility'] = JobMatcher.match_profile_to_job(
            resume_dict,
            profile.to_dict() if profile else {},
            prefs.to_dict() if prefs else {},
            data,
        )
    return jsonify({'job': data})


@jobs_bp.route('/match', methods=['POST'])
def match_job_by_id():
    data = request.get_json(silent=True) or {}
    job_id = data.get('job_id')
    job = db.session.get(Job, job_id) if job_id else None
    if not job:
        return jsonify({'error': 'Valid job_id is required.'}), 404

    uid = session.get('user_id')
    resume_dict = data.get('resume_data') or _get_active_resume_dict(uid)
    if not resume_dict:
        return jsonify({'error': 'No active resume found. Please upload or build a resume first.'}), 400

    profile = UserProfile.query.filter_by(user_id=uid).first() if uid else None
    prefs = UserPreference.query.filter_by(user_id=uid).first() if uid else None
    res = JobMatcher.match_profile_to_job(
        resume_dict,
        profile.to_dict() if profile else {},
        prefs.to_dict() if prefs else {},
        job.to_dict(),
    )

    match_id = None
    if uid:
        resume_obj = Resume.query.filter_by(user_id=uid).first()
        if resume_obj:
            jm = JobMatch(
                resume_id=resume_obj.id,
                user_id=uid,
                job_id=job.id,
                job_title=job.title,
                job_description=job.description[:4000],
                match_score=res['overall_score'],
                score_breakdown=res['breakdown'],
                matched_skills=res['matched_skills'],
                missing_skills=res['missing_skills'],
                suggestions=res['suggested_improvements'],
                eligibility_passed=res['eligibility_passed'],
                eligibility_issues=res['eligibility_issues'],
            )
            db.session.add(jm)
            db.session.commit()
            match_id = jm.id

    return jsonify({'success': True, 'match_id': match_id, 'result': res})


@jobs_bp.route('/match/<int:match_id>/feedback', methods=['POST'])
def match_feedback(match_id: int):
    uid = session.get('user_id')
    jm = db.session.get(JobMatch, match_id)
    if not jm or (jm.user_id is not None and jm.user_id != uid):
        return jsonify({'error': 'Match record not found.'}), 404
    data = request.get_json(silent=True) or {}
    rating = int(data.get('rating', 5))
    jm.feedback_rating = 1 if rating <= 2 else 5
    db.session.commit()
    return jsonify({'success': True, 'feedback_rating': jm.feedback_rating})


@jobs_bp.route('/save', methods=['POST'])
def save_job():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Sign in to save jobs across sessions.'}), 401
    data = request.get_json(silent=True) or {}
    job_id = data.get('job_id')
    job = db.session.get(Job, job_id)
    if not job:
        return jsonify({'error': 'Job not found.'}), 404
    existing = SavedJob.query.filter_by(user_id=uid, job_id=job_id).first()
    if not existing:
        db.session.add(SavedJob(user_id=uid, job_id=job_id, notes=data.get('notes')))
        db.session.commit()
    return jsonify({'success': True, 'saved': True})


@jobs_bp.route('/save/<int:job_id>', methods=['DELETE'])
def unsave_job(job_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    SavedJob.query.filter_by(user_id=uid, job_id=job_id).delete()
    db.session.commit()
    return jsonify({'success': True, 'saved': False})


@jobs_bp.route('/saved', methods=['GET'])
def list_saved_jobs():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    rows = SavedJob.query.filter_by(user_id=uid).order_by(SavedJob.created_at.desc()).all()
    jobs = []
    for r in rows:
        j = db.session.get(Job, r.job_id)
        if j:
            d = j.to_dict()
            d['saved_notes'] = r.notes
            d['saved_at'] = r.created_at.isoformat()
            jobs.append(d)
    return jsonify({'jobs': jobs})


@jobs_bp.route('/alerts', methods=['GET', 'POST'])
def job_alerts():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Sign in required to manage job alerts.'}), 401
    if request.method == 'GET':
        alerts = JobAlert.query.filter_by(user_id=uid).order_by(JobAlert.created_at.desc()).all()
        return jsonify({
            'alerts': [
                {'id': a.id, 'name': a.name, 'query': a.query, 'filters': a.filters_json or {}, 'frequency': a.frequency, 'is_active': a.is_active}
                for a in alerts
            ]
        })
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or data.get('query') or 'Job Alert').strip()
    alert = JobAlert(
        user_id=uid,
        name=name[:120],
        query=data.get('query'),
        filters_json=data.get('filters') or {},
        frequency=data.get('frequency', 'daily'),
    )
    db.session.add(alert)
    db.session.commit()
    return jsonify({'success': True, 'alert_id': alert.id}), 201


@jobs_bp.route('/alerts/<int:alert_id>', methods=['DELETE'])
def delete_job_alert(alert_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    JobAlert.query.filter_by(id=alert_id, user_id=uid).delete()
    db.session.commit()
    return jsonify({'success': True})


@jobs_bp.route('/<int:job_id>/report', methods=['POST'])
def report_job(job_id: int):
    job = db.session.get(Job, job_id)
    if not job:
        return jsonify({'error': 'Job not found.'}), 404
    data = request.get_json(silent=True) or {}
    reason = (data.get('reason') or 'suspicious_listing').strip()
    details = (data.get('details') or '').strip()
    rep = JobReport(job_id=job_id, reporter_user_id=session.get('user_id'), reason=reason[:80], details=details[:2000])
    db.session.add(rep)
    job.is_flagged = True
    db.session.commit()
    return jsonify({'success': True, 'report_id': rep.id, 'message': 'Report submitted for moderation review.'}), 201


@jobs_bp.route('/companies/<company_slug>/research', methods=['GET'])
def company_research(company_slug: str):
    comp = Company.query.filter_by(slug=company_slug).first()
    name = comp.name if comp else company_slug.replace('-', ' ').title()
    data = CompanyResearchService.get_or_generate_profile(name, user_id=session.get('user_id'))
    return jsonify({'company': data})


@jobs_bp.route('/companies/<int:company_id>/follow', methods=['POST'])
def follow_company(company_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    if not CompanyFollow.query.filter_by(user_id=uid, company_id=company_id).first():
        db.session.add(CompanyFollow(user_id=uid, company_id=company_id))
        db.session.commit()
    return jsonify({'success': True, 'following': True})


@jobs_bp.route('/sync', methods=['POST'])
def sync_authorized_feed():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    source_type = (data.get('source_type') or '').lower()
    token = (data.get('token') or data.get('board_token') or '').strip()
    if source_type == 'greenhouse':
        res = JobIngestionService.sync_greenhouse_board(token)
        return jsonify({'success': True, **res})
    if source_type == 'lever':
        res = JobIngestionService.sync_lever_board(token)
        return jsonify({'success': True, **res})
    return jsonify({'error': 'Supported public feed types: greenhouse, lever.'}), 400
