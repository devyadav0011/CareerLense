import os
import uuid
from flask import Blueprint, current_app, jsonify, request, session

from ..models import Resume, ResumeVersion, db
from ..services.ai_service import AIService
from ..services.ats_checker import ATSChecker
from ..services.parser import ResumeParser
from ..services.resume_tailor import ResumeTailorService
from ..services.scorer import ResumeScorer
from ..utils.helpers import safe_remove_file
from ..utils.security import is_allowed_file, rate_limit, sanitize_filename
from ..utils.session_store import SessionStore

resume_bp = Blueprint('resume', __name__, url_prefix='/api/resume')


@resume_bp.route('/upload', methods=['POST'])
@rate_limit(limit=30, window_seconds=300, scope='resume_upload')
def upload_resume():
    if 'resume' not in request.files:
        return jsonify({'error': 'No resume file uploaded.'}), 400

    file = request.files['resume']
    if file.filename == '':
        return jsonify({'error': 'No selected file.'}), 400

    if not is_allowed_file(file.filename):
        return jsonify({'error': 'Invalid file format. Supported formats: PDF, DOCX, TXT, PNG, JPG.'}), 400

    upload_folder = current_app.config['UPLOAD_FOLDER']
    os.makedirs(upload_folder, exist_ok=True)

    safe_name = sanitize_filename(file.filename)
    unique_filename = f'{uuid.uuid4().hex[:12]}_{safe_name}'
    filepath = os.path.join(upload_folder, unique_filename)

    try:
        file.save(filepath)
        file_size = os.path.getsize(filepath)
        max_size = current_app.config['MAX_CONTENT_LENGTH']
        if file_size > max_size:
            safe_remove_file(filepath)
            return jsonify({'error': f'File size exceeds {current_app.config["MAX_UPLOAD_SIZE_MB"]}MB limit.'}), 400

        parsed = ResumeParser.parse_file(filepath)
        raw_text = parsed['raw_text']
        structured = parsed['structured_data']

        if not raw_text.strip():
            safe_remove_file(filepath)
            return jsonify({'error': 'Uploaded resume has no readable text content.'}), 400

        score_res = ResumeScorer.calculate_score(structured, raw_text)
        ats_res = ATSChecker.evaluate(raw_text, structured)
        ai_res = AIService.analyze_resume(structured, raw_text)

        SessionStore.set_current_resume({
            'filename': safe_name,
            'filepath': filepath,
            'raw_text': raw_text,
            'structured_data': structured,
            'scores': score_res,
            'ats': ats_res,
            'ai_analysis': ai_res,
        })

        return jsonify({
            'success': True,
            'filename': safe_name,
            'structured_data': structured,
            'parser_meta': structured.get('parser_meta', {}),
            'scores': score_res,
            'ats': ats_res,
            'ai_analysis': ai_res,
            'message': 'Resume parsed and analyzed successfully!'
        })
    except ValueError as ve:
        safe_remove_file(filepath)
        return jsonify({'error': str(ve)}), 400
    except Exception as e:
        safe_remove_file(filepath)
        return jsonify({'error': f'Resume processing error: {str(e)}'}), 500


@resume_bp.route('/analyze', methods=['POST'])
def analyze_resume():
    data = request.get_json(silent=True) or {}
    structured = data.get('structured_data')
    raw_text = data.get('raw_text')
    job_description = data.get('job_description')

    curr = SessionStore.get_current_resume()
    if not structured or not raw_text:
        if curr:
            structured = structured or curr.get('structured_data')
            raw_text = raw_text or curr.get('raw_text')

    if not structured:
        return jsonify({'error': 'No resume data found to analyze.'}), 400

    raw_text = raw_text or ''
    score_res = ResumeScorer.calculate_score(structured, raw_text)
    ats_res = ATSChecker.evaluate(raw_text, structured, job_description=job_description)
    ai_res = AIService.analyze_resume(structured, raw_text)

    SessionStore.update_current_resume(scores=score_res, ats=ats_res, ai_analysis=ai_res)
    return jsonify({'success': True, 'scores': score_res, 'ats': ats_res, 'ai_analysis': ai_res})


@resume_bp.route('/tailor', methods=['POST'])
def tailor_resume():
    data = request.get_json(silent=True) or {}
    job_description = (data.get('job_description') or '').strip()
    job_title = (data.get('job_title') or 'Target Role').strip()
    save_version = bool(data.get('save_version', False))

    curr = SessionStore.get_current_resume() or {}
    structured = data.get('resume_data') or curr.get('structured_data')
    raw_text = data.get('raw_text') or curr.get('raw_text') or ''

    if not structured:
        return jsonify({'error': 'No active resume found. Please upload or build a resume first.'}), 400

    try:
        res = ResumeTailorService.tailor(
            structured,
            raw_text,
            job_description,
            job_title=job_title,
            user_id=session.get('user_id'),
        )
        rid = data.get('resume_id') or curr.get('resume_id')
        if save_version and session.get('user_id') and rid:
            resume_obj = Resume.query.filter_by(id=rid, user_id=session['user_id']).first()
            if resume_obj:
                next_ver = (ResumeVersion.query.filter_by(resume_id=rid).count() or 0) + 1
                rv = ResumeVersion(
                    resume_id=rid,
                    version_number=next_ver,
                    label=f'Tailored: {job_title}',
                    structured_data=res['tailored_data'],
                    raw_text=raw_text,
                    diff_summary_json={'changes': res['changes']},
                    created_by_ai=True,
                )
                db.session.add(rv)
                db.session.commit()
                res['version_id'] = rv.id
        return jsonify({'success': True, **res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400
    except Exception as e:
        return jsonify({'error': f'Resume tailoring failed: {str(e)}'}), 500


@resume_bp.route('/current', methods=['GET'])
def get_current_resume():
    curr = SessionStore.get_current_resume()
    if not curr:
        return jsonify({'resume': None, 'message': 'No active resume in session.'}), 200

    return jsonify({
        'resume': {
            'resume_id': curr.get('resume_id'),
            'filename': curr.get('filename'),
            'template': curr.get('template', 'modern'),
            'structured_data': curr.get('structured_data', {}),
            'scores': curr.get('scores', {}),
            'ats': curr.get('ats', {}),
            'ai_analysis': curr.get('ai_analysis', {}),
            'job_match': curr.get('job_match', {}),
        }
    })


@resume_bp.route('/current', methods=['DELETE'])
def delete_current_resume():
    curr = SessionStore.get_current_resume()
    if curr and curr.get('filepath'):
        safe_remove_file(curr['filepath'])
    SessionStore.clear()
    return jsonify({'success': True, 'message': 'Resume data and temporary files deleted successfully.'})


@resume_bp.route('/clear-session', methods=['POST'])
def clear_session():
    curr = SessionStore.get_current_resume()
    if curr and curr.get('filepath'):
        safe_remove_file(curr['filepath'])
    SessionStore.clear()
    session.clear()
    return jsonify({'success': True, 'message': 'Session cleared successfully.'})
