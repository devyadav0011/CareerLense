from datetime import datetime, timezone
from flask import Blueprint, jsonify, request, session

from ..models import (
    Application,
    AuditLog,
    CareerRoadmap,
    Certification,
    Education,
    Experience,
    Project,
    Resume,
    User,
    UserConsent,
    UserPreference,
    UserProfile,
    UserSkill,
    db,
)
from ..utils.session_store import SessionStore

profile_bp = Blueprint('profile', __name__, url_prefix='/api/profile')


def _compute_completeness(profile: UserProfile, prefs: UserPreference, skills_cnt: int, edu_cnt: int, exp_cnt: int) -> int:
    score = 0
    if profile.full_name:
        score += 15
    if profile.headline:
        score += 10
    if profile.phone and profile.location:
        score += 10
    if profile.summary:
        score += 15
    if skills_cnt >= 3:
        score += 15
    if edu_cnt >= 1:
        score += 15
    if exp_cnt >= 1:
        score += 10
    if prefs.target_roles_json:
        score += 10
    return min(100, score)


@profile_bp.route('', methods=['GET'])
def get_profile():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    profile = UserProfile.query.filter_by(user_id=uid).first()
    if not profile:
        profile = UserProfile(user_id=uid, full_name=user.name)
        db.session.add(profile)
    prefs = UserPreference.query.filter_by(user_id=uid).first()
    if not prefs:
        prefs = UserPreference(user_id=uid)
        db.session.add(prefs)
    db.session.commit()

    skills = [{'id': s.id, 'name': s.name, 'category': s.category, 'proficiency': s.proficiency} for s in UserSkill.query.filter_by(user_id=uid).all()]
    education = [{'id': e.id, 'institution': e.institution, 'degree': e.degree, 'field': e.field, 'start_year': e.start_year, 'end_year': e.end_year, 'gpa': e.gpa, 'percentage': e.percentage} for e in Education.query.filter_by(user_id=uid).all()]
    experience = [{'id': x.id, 'company': x.company, 'position': x.position, 'employment_type': x.employment_type, 'location': x.location, 'start_date': x.start_date, 'end_date': x.end_date, 'description': x.description} for x in Experience.query.filter_by(user_id=uid).all()]
    projects = [{'id': p.id, 'name': p.name, 'technologies': p.technologies, 'github_url': p.github_url, 'live_url': p.live_url, 'description': p.description} for p in Project.query.filter_by(user_id=uid).all()]
    certs = [{'id': c.id, 'name': c.name, 'issuer': c.issuer, 'issue_date': c.issue_date, 'credential_url': c.credential_url} for c in Certification.query.filter_by(user_id=uid).all()]

    profile.completeness_pct = _compute_completeness(profile, prefs, len(skills), len(education), len(experience))
    db.session.commit()

    return jsonify({
        'user': user.to_dict(),
        'profile': profile.to_dict(),
        'preferences': prefs.to_dict(),
        'skills': skills,
        'education': education,
        'experience': experience,
        'projects': projects,
        'certifications': certs,
    })


@profile_bp.route('', methods=['PUT'])
def update_profile():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    profile = UserProfile.query.filter_by(user_id=uid).first() or UserProfile(user_id=uid)
    prefs = UserPreference.query.filter_by(user_id=uid).first() or UserPreference(user_id=uid)
    db.session.add(profile)
    db.session.add(prefs)

    p_in = data.get('profile', data)
    for field in (
        'full_name', 'headline', 'phone', 'location', 'summary', 'career_goals',
        'work_authorization', 'notice_period', 'availability', 'salary_currency',
        'github_url', 'linkedin_url', 'portfolio_url',
    ):
        if field in p_in:
            setattr(profile, field, p_in[field])
    for int_field in ('expected_salary_min', 'expected_salary_max'):
        if int_field in p_in:
            setattr(profile, int_field, p_in[int_field])
    for bool_field in ('is_public', 'open_to_work', 'allow_indexing'):
        if bool_field in p_in:
            setattr(profile, bool_field, bool(p_in[bool_field]))

    pr_in = data.get('preferences', {})
    if 'target_roles' in pr_in:
        prefs.target_roles_json = pr_in['target_roles']
    if 'preferred_industries' in pr_in:
        prefs.preferred_industries_json = pr_in['preferred_industries']
    if 'preferred_locations' in pr_in:
        prefs.preferred_locations_json = pr_in['preferred_locations']
    if 'remote_preference' in pr_in:
        prefs.remote_preference = pr_in['remote_preference']
    if 'employment_types' in pr_in:
        prefs.employment_types_json = pr_in['employment_types']

    if 'skills' in data and isinstance(data['skills'], list):
        UserSkill.query.filter_by(user_id=uid).delete()
        for sk in data['skills']:
            name = sk.get('name') if isinstance(sk, dict) else str(sk)
            if name and name.strip():
                db.session.add(UserSkill(
                    user_id=uid,
                    name=name.strip(),
                    category=sk.get('category', 'general') if isinstance(sk, dict) else 'general',
                ))

    if 'education' in data and isinstance(data['education'], list):
        Education.query.filter_by(user_id=uid).delete()
        for ed in data['education']:
            if ed.get('institution'):
                db.session.add(Education(
                    user_id=uid, institution=ed['institution'], degree=ed.get('degree'),
                    field=ed.get('field'), start_year=ed.get('start_year'), end_year=ed.get('end_year'),
                    gpa=ed.get('gpa'), percentage=ed.get('percentage'),
                ))

    if 'experience' in data and isinstance(data['experience'], list):
        Experience.query.filter_by(user_id=uid).delete()
        for ex in data['experience']:
            if ex.get('company') or ex.get('position'):
                db.session.add(Experience(
                    user_id=uid, company=ex.get('company', ''), position=ex.get('position', ''),
                    location=ex.get('location'), start_date=ex.get('start_date'), end_date=ex.get('end_date'),
                    description=ex.get('description'),
                ))

    if 'projects' in data and isinstance(data['projects'], list):
        Project.query.filter_by(user_id=uid).delete()
        for pr in data['projects']:
            if pr.get('name'):
                db.session.add(Project(
                    user_id=uid, name=pr['name'], technologies=pr.get('technologies'),
                    github_url=pr.get('github_url'), live_url=pr.get('live_url'),
                    description=pr.get('description'),
                ))

    if 'certifications' in data and isinstance(data['certifications'], list):
        Certification.query.filter_by(user_id=uid).delete()
        for ct in data['certifications']:
            if ct.get('name'):
                db.session.add(Certification(
                    user_id=uid, name=ct['name'], issuer=ct.get('issuer'),
                    issue_date=ct.get('issue_date'), credential_url=ct.get('credential_url'),
                ))

    db.session.commit()
    return jsonify({'success': True, 'profile': profile.to_dict(), 'preferences': prefs.to_dict()})


@profile_bp.route('/sync-from-session', methods=['POST'])
def sync_from_session_resume():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    curr = SessionStore.get_current_resume()
    if not curr or not curr.get('structured_data'):
        return jsonify({'error': 'No active session resume to import.'}), 400
    s = curr['structured_data']
    pi = s.get('personal_info', {})
    profile = UserProfile.query.filter_by(user_id=uid).first() or UserProfile(user_id=uid)
    db.session.add(profile)
    profile.full_name = pi.get('full_name') or profile.full_name
    profile.headline = pi.get('title') or profile.headline
    profile.phone = pi.get('phone') or profile.phone
    profile.location = pi.get('location') or profile.location
    profile.summary = pi.get('summary') or profile.summary
    profile.linkedin_url = pi.get('linkedin') or profile.linkedin_url
    profile.github_url = pi.get('github') or profile.github_url
    profile.portfolio_url = pi.get('portfolio') or profile.portfolio_url
    profile.confirmed_json = s

    UserSkill.query.filter_by(user_id=uid).delete()
    for sk in (s.get('skills', {}).get('all') or []):
        db.session.add(UserSkill(user_id=uid, name=sk, verified_source='resume'))

    db.session.commit()
    return jsonify({'success': True, 'profile': profile.to_dict()})


@profile_bp.route('/export', methods=['GET'])
def export_my_data():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    profile = UserProfile.query.filter_by(user_id=uid).first()
    prefs = UserPreference.query.filter_by(user_id=uid).first()
    resumes = [r.to_dict() for r in Resume.query.filter_by(user_id=uid).all()]
    apps = [a.to_dict() for a in Application.query.filter_by(user_id=uid).all()]
    roadmaps = [rm.to_dict() for rm in CareerRoadmap.query.filter_by(user_id=uid).all()]
    consents = [
        {'consent_type': c.consent_type, 'granted': bool(c.granted), 'created_at': c.created_at.isoformat()}
        for c in UserConsent.query.filter_by(user_id=uid).all()
    ]
    return jsonify({
        'exported_at': datetime.now(timezone.utc).isoformat(),
        'user': user.to_dict(),
        'profile': profile.to_dict() if profile else {},
        'preferences': prefs.to_dict() if prefs else {},
        'resumes': resumes,
        'applications': apps,
        'roadmaps': roadmaps,
        'consents': consents,
    })


@profile_bp.route('/account', methods=['DELETE'])
def delete_my_account():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    if not user:
        return jsonify({'error': 'User not found.'}), 404
    db.session.add(AuditLog(actor_user_id=None, action='account_deleted', resource_type='user', resource_id=str(uid)))
    db.session.delete(user)
    db.session.commit()
    SessionStore.clear()
    session.clear()
    return jsonify({'success': True, 'message': 'Account and personal data deleted permanently.'})
