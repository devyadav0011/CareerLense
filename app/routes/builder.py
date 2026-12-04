import secrets
from flask import Blueprint, jsonify, request, send_file, session

from ..models import Resume, ResumeVersion, db
from ..services.ats_checker import ATSChecker
from ..services.pdf_service import PDFService
from ..services.scorer import ResumeScorer
from ..utils.session_store import SessionStore

builder_bp = Blueprint('builder', __name__, url_prefix='/api/builder')


def _build_raw_text(data: dict) -> str:
    raw_lines = []
    info = data.get('personal_info', {}) or {}
    raw_lines.append(info.get('full_name', ''))
    raw_lines.append(info.get('title', ''))
    raw_lines.append(f"{info.get('email', '')} {info.get('phone', '')} {info.get('location', '')}")
    raw_lines.append(info.get('summary', ''))

    raw_lines.append('EXPERIENCE')
    for exp in data.get('experience', []) or []:
        raw_lines.append(f"{exp.get('position', '')} at {exp.get('company', '')}")
        raw_lines.append(exp.get('description', ''))

    raw_lines.append('EDUCATION')
    for edu in data.get('education', []) or []:
        raw_lines.append(f"{edu.get('degree', '')} from {edu.get('institution', '')}")

    raw_lines.append('SKILLS')
    skills = data.get('skills', {})
    if isinstance(skills, dict):
        raw_lines.append(', '.join(skills.get('all', [])))
    elif isinstance(skills, list):
        raw_lines.append(', '.join(skills))

    raw_lines.append('PROJECTS')
    for proj in data.get('projects', []) or []:
        raw_lines.append(f"{proj.get('name', '')} {proj.get('technologies', '')}")
        raw_lines.append(proj.get('description', ''))

    return '\n'.join(l for l in raw_lines if l)


@builder_bp.route('/save', methods=['POST'])
def save_builder():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No resume data provided.'}), 400

    raw_text = _build_raw_text(data)
    score_res = ResumeScorer.calculate_score(data, raw_text)
    ats_res = ATSChecker.evaluate(raw_text, data)
    template = data.get('template', 'modern')

    curr = SessionStore.get_current_resume() or {}
    SessionStore.set_current_resume({
        'resume_id': curr.get('resume_id'),
        'filename': f"{(data.get('personal_info') or {}).get('full_name', 'Resume')}.pdf",
        'raw_text': raw_text,
        'structured_data': data,
        'template': template,
        'scores': score_res,
        'ats': ats_res,
    })

    # If user is logged in and editing an existing saved resume, also snapshot version if requested
    uid = session.get('user_id')
    if uid and data.get('save_version') and curr.get('resume_id'):
        r = Resume.query.filter_by(id=curr['resume_id'], user_id=uid).first()
        if r:
            r.structured_data = data
            r.raw_text = raw_text
            r.template = template
            next_v = (ResumeVersion.query.filter_by(resume_id=r.id).count() or 0) + 1
            db.session.add(ResumeVersion(
                resume_id=r.id,
                version_number=next_v,
                label=data.get('version_label') or f'Manual Edit v{next_v}',
                structured_data=data,
                raw_text=raw_text,
            ))
            db.session.commit()

    return jsonify({
        'success': True,
        'scores': score_res,
        'ats': ats_res,
        'message': 'Resume saved to current session successfully!'
    })


@builder_bp.route('/update', methods=['PUT'])
def update_builder():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No update data provided.'}), 400

    curr = SessionStore.get_current_resume() or {'structured_data': {}}
    structured = curr.get('structured_data', {})
    section = data.get('section')
    content = data.get('content')

    if section and content is not None:
        structured[section] = content
        SessionStore.update_current_resume(structured_data=structured)
        return jsonify({'success': True, 'structured_data': structured})

    return jsonify({'error': 'Section and content required.'}), 400


@builder_bp.route('/preview', methods=['POST'])
def preview_builder():
    data = request.get_json(silent=True) or {}
    template = data.get('template', 'modern')
    curr = SessionStore.get_current_resume() or {}
    structured = data.get('resume_data') or curr.get('structured_data')

    if not structured:
        return jsonify({'error': 'No resume data available for preview.'}), 400

    return jsonify({'success': True, 'template': template, 'resume_data': structured})


@builder_bp.route('/export', methods=['POST'])
def export_builder():
    data = request.get_json(silent=True) or {}
    curr = SessionStore.get_current_resume() or {}
    structured = data.get('resume_data') or curr.get('structured_data')
    template = data.get('template', 'modern')
    export_format = (data.get('format') or 'pdf').lower()

    if not structured:
        return jsonify({'error': 'No resume data to export.'}), 400

    try:
        name = (structured.get('personal_info') or {}).get('full_name', 'Resume')
        clean_name = ''.join(c for c in name if c.isalnum() or c in (' ', '_', '-')).strip() or 'Resume'
        if export_format == 'docx':
            docx_stream = PDFService.generate_resume_docx(structured)
            return send_file(
                docx_stream,
                mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                as_attachment=True,
                download_name=f'{clean_name}_CareerLense.docx',
            )
        pdf_stream = PDFService.generate_resume_pdf(
            structured,
            template=template,
            section_order=data.get('section_order') or structured.get('section_order'),
            custom_sections=data.get('custom_sections') or structured.get('custom_sections'),
        )
        return send_file(
            pdf_stream,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'{clean_name}_CareerLense.pdf',
        )
    except Exception as e:
        return jsonify({'error': f'Export failed: {str(e)}'}), 500


@builder_bp.route('/share', methods=['POST'])
def toggle_public_share():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Sign in required to create a persistent shareable link.'}), 401
    data = request.get_json(silent=True) or {}
    resume_id = data.get('resume_id')
    resume = Resume.query.filter_by(id=resume_id, user_id=uid).first() if resume_id else Resume.query.filter_by(user_id=uid).first()
    if not resume:
        return jsonify({'error': 'Save a resume to your account first before sharing.'}), 404
    enable = bool(data.get('enable', True))
    if enable and not resume.share_slug:
        resume.share_slug = f'r-{secrets.token_urlsafe(6).lower()}'
    resume.is_public_shared = enable
    db.session.commit()
    return jsonify({
        'success': True,
        'is_public_shared': resume.is_public_shared,
        'share_slug': resume.share_slug,
        'share_url': f'/r/{resume.share_slug}' if resume.is_public_shared else None,
    })
