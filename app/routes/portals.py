import csv
import io
from flask import Blueprint, Response, jsonify, request, session

from ..models import (
    Application,
    CollegeAccount,
    CollegeMember,
    EmployerAccount,
    EmployerMember,
    Job,
    PlacementDrive,
    User,
    UserProfile,
    db,
)
from ..services.job_ingestion import JobIngestionService
from ..utils.helpers import slugify

portals_bp = Blueprint('portals', __name__, url_prefix='/api')


# --- CareerLense Hire (Employer Portal) ---

@portals_bp.route('/employers/register', methods=['POST'])
def register_employer():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    company_name = (data.get('company_name') or '').strip()
    work_email = (data.get('work_email') or '').strip().lower()
    if not company_name or not work_email:
        return jsonify({'error': 'company_name and work_email are required.'}), 400

    acct = EmployerAccount.query.filter_by(owner_user_id=uid).first()
    if acct:
        return jsonify({'error': 'Employer account already exists for this user.'}), 409

    acct = EmployerAccount(
        owner_user_id=uid,
        company_name=company_name,
        work_email=work_email,
        website=data.get('website'),
        verification_status='pending',
    )
    db.session.add(acct)
    db.session.flush()
    db.session.add(EmployerMember(employer_account_id=acct.id, user_id=uid, role='admin'))
    user = db.session.get(User, uid)
    if user and user.role == 'user':
        user.role = 'employer'
    db.session.commit()
    return jsonify({'success': True, 'employer': {'id': acct.id, 'company_name': acct.company_name, 'verification_status': acct.verification_status}}), 201


def _get_employer_account(uid: int) -> EmployerAccount | None:
    member = EmployerMember.query.filter_by(user_id=uid).first()
    if not member:
        return None
    return db.session.get(EmployerAccount, member.employer_account_id)


@portals_bp.route('/employers/dashboard', methods=['GET'])
def employer_dashboard():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    acct = _get_employer_account(uid)
    if not acct:
        return jsonify({'has_employer_account': False}), 200
    jobs = Job.query.filter_by(employer_account_id=acct.id).order_by(Job.created_at.desc()).all()
    job_ids = [j.id for j in jobs]
    applicants = Application.query.filter(Application.job_id.in_(job_ids)).all() if job_ids else []
    return jsonify({
        'has_employer_account': True,
        'employer': {
            'id': acct.id,
            'company_name': acct.company_name,
            'verification_status': acct.verification_status,
            'website': acct.website,
        },
        'jobs': [j.to_dict() for j in jobs],
        'applicants': [
            {
                'application_id': a.id,
                'job_id': a.job_id,
                'job_title': a.job_title,
                'candidate_id': a.user_id,
                'employer_stage': a.employer_stage,
                'compatibility_score': a.compatibility_score,
                'submitted_at': a.submitted_at.isoformat() if a.submitted_at else None,
            }
            for a in applicants
        ],
    })


@portals_bp.route('/employers/jobs', methods=['POST'])
def employer_publish_job():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    acct = _get_employer_account(uid)
    if not acct:
        return jsonify({'error': 'Create an employer account first.'}), 403
    data = request.get_json(silent=True) or {}
    try:
        job, _ = JobIngestionService.upsert_job({
            **data,
            'company_name': acct.company_name,
            'employer_account_id': acct.id,
            'direct_apply_enabled': True,
            'verified_employer': acct.verification_status == 'verified',
            'source_provenance': f'employer:{acct.id}',
            'apply_url': data.get('apply_url') or f'https://careerlense.xyz/jobs',
        })
        return jsonify({'success': True, 'job': job.to_dict()}), 201
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@portals_bp.route('/employers/applicants/<int:app_id>/stage', methods=['PUT'])
def employer_update_stage(app_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    acct = _get_employer_account(uid)
    if not acct:
        return jsonify({'error': 'Employer access required.'}), 403
    app_obj = db.session.get(Application, app_id)
    job = db.session.get(Job, app_obj.job_id) if (app_obj and app_obj.job_id) else None
    if not job or job.employer_account_id != acct.id:
        return jsonify({'error': 'Cross-tenant access denied.'}), 403
    data = request.get_json(silent=True) or {}
    stage = data.get('stage')
    valid_stages = {'new_applicants', 'screening', 'shortlisted', 'interview', 'offer', 'hired', 'rejected'}
    if stage not in valid_stages:
        return jsonify({'error': f'Invalid stage. Must be one of {sorted(valid_stages)}'}), 400
    app_obj.employer_stage = stage
    db.session.commit()
    return jsonify({'success': True, 'employer_stage': stage})


@portals_bp.route('/employers/candidates/search', methods=['GET'])
def employer_search_opted_in_candidates():
    uid = session.get('user_id')
    if not uid or not _get_employer_account(uid):
        return jsonify({'error': 'Employer access required.'}), 403
    q = (request.args.get('q') or '').strip().lower()
    profiles = UserProfile.query.filter_by(is_public=True, open_to_work=True).limit(50).all()
    results = []
    for p in profiles:
        if q and q not in f'{p.headline or ""} {p.summary or ""} {p.location or ""}'.lower():
            continue
        results.append({
            'user_id': p.user_id,
            'full_name': p.full_name,
            'headline': p.headline,
            'location': p.location,
            'completeness_pct': p.completeness_pct,
        })
    return jsonify({'candidates': results})


# --- CareerLense Campus (College Placement Portal) ---

@portals_bp.route('/colleges/register', methods=['POST'])
def register_college():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    code = slugify(data.get('code') or name)[:40]
    if not name or not code:
        return jsonify({'error': 'College name is required.'}), 400
    if CollegeAccount.query.filter_by(code=code).first():
        return jsonify({'error': 'A college with this code already exists.'}), 409
    col = CollegeAccount(
        admin_user_id=uid,
        name=name,
        code=code,
        city=data.get('city'),
        website=data.get('website'),
        departments_json=data.get('departments') or ['Computer Science', 'Information Technology', 'Electronics'],
    )
    db.session.add(col)
    db.session.flush()
    db.session.add(CollegeMember(college_account_id=col.id, user_id=uid, role='tpo_admin'))
    user = db.session.get(User, uid)
    if user and user.role == 'user':
        user.role = 'college_admin'
    db.session.commit()
    return jsonify({'success': True, 'college': {'id': col.id, 'name': col.name, 'code': col.code}}), 201


def _get_college_member(uid: int) -> CollegeMember | None:
    return CollegeMember.query.filter_by(user_id=uid).first()


@portals_bp.route('/colleges/dashboard', methods=['GET'])
def college_dashboard():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    mem = _get_college_member(uid)
    if not mem:
        return jsonify({'has_college': False}), 200
    col = db.session.get(CollegeAccount, mem.college_account_id)
    if mem.role not in ('tpo_admin', 'dept_coordinator'):
        drives = PlacementDrive.query.filter_by(college_account_id=col.id).all()
        return jsonify({
            'has_college': True,
            'role': mem.role,
            'college': {'id': col.id, 'name': col.name, 'code': col.code},
            'drives': [{'id': d.id, 'company_name': d.company_name, 'role_title': d.role_title, 'min_cgpa': d.min_cgpa, 'status': d.status} for d in drives],
        })

    # Strict tenant isolation: only return consented students belonging to THIS college_account_id
    students = CollegeMember.query.filter_by(college_account_id=col.id, role='student').all()
    drives = PlacementDrive.query.filter_by(college_account_id=col.id).order_by(PlacementDrive.created_at.desc()).all()
    student_rows = []
    for s in students:
        u = db.session.get(User, s.user_id)
        student_rows.append({
            'user_id': s.user_id,
            'name': u.name if (u and s.consent_share_profile) else f'Student #{s.user_id} (Private)',
            'department': s.department,
            'graduation_year': s.graduation_year,
            'cgpa': s.cgpa if s.consent_share_profile else None,
            'active_backlogs': s.active_backlogs,
            'consent_share_profile': bool(s.consent_share_profile),
        })
    return jsonify({
        'has_college': True,
        'role': mem.role,
        'college': {'id': col.id, 'name': col.name, 'code': col.code, 'departments': col.departments_json or []},
        'students': student_rows,
        'drives': [
            {'id': d.id, 'company_name': d.company_name, 'role_title': d.role_title, 'package_lpa': d.package_lpa, 'min_cgpa': d.min_cgpa, 'status': d.status}
            for d in drives
        ],
    })


@portals_bp.route('/colleges/drives', methods=['POST'])
def create_placement_drive():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    mem = _get_college_member(uid)
    if not mem or mem.role not in ('tpo_admin', 'dept_coordinator'):
        return jsonify({'error': 'College TPO administrator access required.'}), 403
    data = request.get_json(silent=True) or {}
    drive = PlacementDrive(
        college_account_id=mem.college_account_id,
        company_name=data.get('company_name', ''),
        role_title=data.get('role_title', ''),
        package_lpa=data.get('package_lpa'),
        min_cgpa=data.get('min_cgpa'),
        allowed_departments_json=data.get('allowed_departments') or [],
        max_backlogs=int(data.get('max_backlogs', 0)),
    )
    db.session.add(drive)
    db.session.commit()
    return jsonify({'success': True, 'drive_id': drive.id}), 201


@portals_bp.route('/colleges/export.csv', methods=['GET'])
def export_college_students_csv():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    mem = _get_college_member(uid)
    if not mem or mem.role not in ('tpo_admin', 'dept_coordinator'):
        return jsonify({'error': 'College TPO access required.'}), 403
    students = CollegeMember.query.filter_by(college_account_id=mem.college_account_id, role='student', consent_share_profile=True).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['User ID', 'Name', 'Department', 'Graduation Year', 'CGPA', 'Backlogs'])
    for s in students:
        u = db.session.get(User, s.user_id)
        writer.writerow([s.user_id, u.name if u else '', s.department or '', s.graduation_year or '', s.cgpa or '', s.active_backlogs])
    return Response(buf.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=campus_placement_report.csv'})
