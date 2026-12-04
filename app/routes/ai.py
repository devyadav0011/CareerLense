from flask import Blueprint, jsonify, request, session

from ..models import CareerRoadmap, CoverLetter, InterviewSession, Resume, db
from ..services.ai_service import AIService, CareerAgentService
from ..services.interview_coach import InterviewCoachService
from ..services.roadmap_service import RoadmapService
from ..services.writing_tools import WRITING_TOOL_TYPES, WritingToolsService
from ..utils.security import rate_limit
from ..utils.session_store import SessionStore

ai_bp = Blueprint('ai', __name__, url_prefix='/api')


def _get_resume_context(payload: dict):
    structured = payload.get('resume_context') or payload.get('structured_data') or payload.get('resume_data')
    raw_text = payload.get('raw_text')
    curr = SessionStore.get_current_resume()
    if not structured and curr:
        structured = curr.get('structured_data')
        raw_text = raw_text or curr.get('raw_text')
    if not structured and session.get('user_id'):
        r = Resume.query.filter_by(user_id=session['user_id']).order_by(Resume.is_primary.desc(), Resume.updated_at.desc()).first()
        if r:
            structured = r.structured_data
            raw_text = r.raw_text
    job_match = curr.get('job_match') if curr else None
    job_ctx = payload.get('job_context') or (job_match.get('job_description') if job_match else None)
    return structured, raw_text, job_ctx


@ai_bp.route('/ai/analyze', methods=['POST'])
@rate_limit(limit=30, window_seconds=300, scope='ai_analyze')
def ai_analyze():
    data = request.get_json(silent=True) or {}
    structured, raw_text, _ = _get_resume_context(data)
    if not structured:
        return jsonify({'error': 'No resume found for AI analysis.'}), 400
    try:
        analysis = AIService.analyze_resume(structured, raw_text or '', user_id=session.get('user_id'))
        return jsonify({'success': True, 'analysis': analysis})
    except Exception as e:
        return jsonify({'error': f'AI analysis failed: {str(e)}'}), 500


@ai_bp.route('/ai/improve', methods=['POST'])
@rate_limit(limit=40, window_seconds=300, scope='ai_improve')
def ai_improve():
    data = request.get_json(silent=True) or {}
    section = data.get('section', 'General')
    content = data.get('content', '').strip()
    mode = data.get('mode', 'Professional')
    job_context = data.get('job_context')
    if not content:
        return jsonify({'error': 'Please provide text content to improve.'}), 400
    valid_modes = ['Professional', 'Concise', 'Technical', 'Entry-Level', 'Impact-Focused', 'ATS-Friendly']
    if mode not in valid_modes:
        mode = 'Professional'
    try:
        improved = AIService.rewrite_section(section, content, mode, job_context, user_id=session.get('user_id'))
        return jsonify({'success': True, 'original': content, 'improved': improved, 'mode': mode, 'section': section})
    except Exception as e:
        return jsonify({'error': f'AI rewrite failed: {str(e)}'}), 500


@ai_bp.route('/ai/summarize', methods=['POST'])
def ai_summarize():
    data = request.get_json(silent=True) or {}
    summary = data.get('summary', '').strip()
    if not summary and 'resume_data' in data:
        summary = data['resume_data'].get('personal_info', {}).get('summary', '').strip()
    mode = data.get('mode', 'Professional')
    if not summary:
        curr = SessionStore.get_current_resume() or {}
        summary = curr.get('structured_data', {}).get('personal_info', {}).get('summary', '').strip()
    if not summary:
        return jsonify({'error': 'No summary text provided to optimize.'}), 400
    try:
        improved = AIService.rewrite_section('Summary', summary, mode, user_id=session.get('user_id'))
        return jsonify({'success': True, 'original': summary, 'improved': improved, 'summary': improved})
    except Exception as e:
        return jsonify({'error': f'Summary optimization failed: {str(e)}'}), 500


@ai_bp.route('/ai/project', methods=['POST'])
def ai_project():
    data = request.get_json(silent=True) or {}
    project_desc = data.get('description', '').strip() or data.get('details', '').strip()
    mode = data.get('mode', 'Technical')
    if not project_desc:
        return jsonify({'error': 'No project description provided.'}), 400
    try:
        improved = AIService.rewrite_section('Project Description', project_desc, mode, user_id=session.get('user_id'))
        return jsonify({'success': True, 'original': project_desc, 'improved': improved, 'bullet_points': [improved] if isinstance(improved, str) else improved})
    except Exception as e:
        return jsonify({'error': f'Project optimization failed: {str(e)}'}), 500


@ai_bp.route('/ai/chat', methods=['POST'])
@rate_limit(limit=40, window_seconds=300, scope='ai_chat')
def ai_chat():
    data = request.get_json(silent=True) or {}
    message = data.get('message', '').strip()
    if not message:
        return jsonify({'error': 'Please provide a message or question.'}), 400

    resume_context, _, job_context = _get_resume_context(data)
    try:
        agent_res = CareerAgentService.run_agent(
            message=message,
            user_id=session.get('user_id'),
            resume_context=resume_context,
            job_context=job_context,
            confirmed_action=data.get('confirmed_action'),
        )
        return jsonify({'success': True, **agent_res})
    except Exception as e:
        return jsonify({'error': f'CareerLense AI encountered an error: {str(e)}'}), 500


@ai_bp.route('/ai/cover-letter', methods=['POST'])
@rate_limit(limit=40, window_seconds=300, scope='ai_writing')
def ai_cover_letter():
    data = request.get_json(silent=True) or {}
    resume_context, _, job_ctx = _get_resume_context(data)
    tool_type = (data.get('tool_type') or 'cover_letter').strip()
    res = WritingToolsService.generate(
        tool_type=tool_type,
        resume_data=resume_context or {},
        job_description=data.get('job_description') or job_ctx or '',
        job_title=data.get('job_title', 'Target Role'),
        company_name=data.get('company_name', 'Hiring Team'),
        tone=data.get('tone', 'professional'),
        language=data.get('language', 'en'),
        custom_notes=data.get('custom_notes', ''),
        user_id=session.get('user_id'),
    )
    uid = session.get('user_id')
    if uid and data.get('save'):
        cl = CoverLetter(
            user_id=uid,
            company_name=data.get('company_name'),
            job_title=data.get('job_title'),
            tool_type=res['tool_type'],
            tone=res['tone'],
            language=res['language'],
            content=res['content'],
        )
        db.session.add(cl)
        db.session.commit()
        res['id'] = cl.id
    return jsonify({'success': True, 'available_tools': WRITING_TOOL_TYPES, **res})


@ai_bp.route('/ai/skill-gap', methods=['POST'])
def ai_skill_gap():
    data = request.get_json(silent=True) or {}
    resume_context, _, _ = _get_resume_context(data)
    skills = data.get('skills') or ((resume_context or {}).get('skills') or {}).get('all', [])
    target_role = data.get('target_role') or 'Software Engineer'
    jd = data.get('job_description') or ''
    res = RoadmapService.analyze_skill_gap(skills, target_role=target_role, job_description=jd)
    return jsonify({'success': True, **res})


@ai_bp.route('/ai/career-roadmap', methods=['GET', 'POST'])
def ai_career_roadmap():
    uid = session.get('user_id')
    if request.method == 'GET':
        if not uid:
            return jsonify({'roadmaps': []})
        rms = CareerRoadmap.query.filter_by(user_id=uid).order_by(CareerRoadmap.created_at.desc()).all()
        return jsonify({'roadmaps': [r.to_dict() for r in rms]})

    data = request.get_json(silent=True) or {}
    resume_context, _, _ = _get_resume_context(data)
    skills = data.get('skills') or ((resume_context or {}).get('skills') or {}).get('all', [])
    target_role = data.get('target_role', 'Software Engineer')
    horizon = data.get('horizon', '6-month')
    rm = RoadmapService.generate_roadmap(
        target_role=target_role,
        current_skills=skills,
        horizon=horizon,
        user_id=uid,
        save=bool(uid and data.get('save', True)),
    )
    return jsonify({'success': True, 'roadmap': rm})


@ai_bp.route('/ai/career-roadmap/<int:roadmap_id>/milestone', methods=['PUT'])
def toggle_roadmap_milestone(roadmap_id: int):
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    rm = CareerRoadmap.query.filter_by(id=roadmap_id, user_id=uid).first()
    if not rm:
        return jsonify({'error': 'Roadmap not found.'}), 404
    data = request.get_json(silent=True) or {}
    mid = data.get('milestone_id')
    milestones = list(rm.milestones_json or [])
    for m in milestones:
        if m.get('id') == mid:
            m['completed'] = bool(data.get('completed', not m.get('completed', False)))
    rm.milestones_json = milestones
    done = sum(1 for m in milestones if m.get('completed'))
    rm.progress_pct = int(round((done / max(1, len(milestones))) * 100))
    db.session.commit()
    return jsonify({'success': True, 'roadmap': rm.to_dict()})


# --- AI Interview Coach APIs ---

@ai_bp.route('/interviews', methods=['GET'])
def list_interviews():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'sessions': []})
    sessions = InterviewSession.query.filter_by(user_id=uid).order_by(InterviewSession.created_at.desc()).limit(20).all()
    return jsonify({'sessions': [s.to_dict() for s in sessions]})


@ai_bp.route('/interviews/start', methods=['POST'])
def start_interview():
    data = request.get_json(silent=True) or {}
    resume_context, _, _ = _get_resume_context(data)
    try:
        sess = InterviewCoachService.start_session(
            role=data.get('role', 'Software Engineer'),
            interview_type=data.get('interview_type', 'technical'),
            difficulty=data.get('difficulty', 'intermediate'),
            duration_minutes=int(data.get('duration_minutes', 20)),
            modality=data.get('modality', 'text'),
            company_name=data.get('company_name'),
            media_consent=bool(data.get('media_consent', False)),
            user_id=session.get('user_id'),
            resume_data=resume_context,
        )
        return jsonify({'success': True, 'session': sess.to_dict(), 'ethical_notice': InterviewCoachService.ETHICAL_NOTICE}), 201
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@ai_bp.route('/interviews/<int:session_id>/answer', methods=['POST'])
def answer_interview(session_id: int):
    uid = session.get('user_id')
    sess = db.session.get(InterviewSession, session_id)
    if not sess or (sess.user_id is not None and sess.user_id != uid):
        return jsonify({'error': 'Interview session not found.'}), 404
    data = request.get_json(silent=True) or {}
    ans = (data.get('answer') or '').strip()
    if not ans:
        return jsonify({'error': 'Please provide your interview answer.'}), 400
    try:
        res = InterviewCoachService.submit_answer(session_id, ans, question_index=data.get('question_index'))
        return jsonify({'success': True, **res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 404


@ai_bp.route('/interviews/<int:session_id>', methods=['DELETE'])
def delete_interview(session_id: int):
    uid = session.get('user_id')
    sess = db.session.get(InterviewSession, session_id)
    if not sess or (sess.user_id is not None and sess.user_id != uid):
        return jsonify({'error': 'Interview session not found.'}), 404
    db.session.delete(sess)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Interview recording/transcript deleted.'})
