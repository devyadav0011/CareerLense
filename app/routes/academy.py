from flask import Blueprint, jsonify, request, session

from ..models import AssessmentAttempt, LearningProgress
from ..services.academy_service import AcademyService
from ..utils.security import rate_limit

academy_bp = Blueprint('academy', __name__, url_prefix='/api/academy')


@academy_bp.route('/catalog', methods=['GET'])
def get_catalog():
    data = AcademyService.get_catalog()
    uid = session.get('user_id')
    progress = []
    if uid:
        rows = LearningProgress.query.filter_by(user_id=uid).order_by(LearningProgress.completed_at.desc()).limit(20).all()
        progress = [{'module': r.module_slug, 'challenge_id': r.challenge_id, 'streak': r.streak_days, 'badges': r.badges_json or []} for r in rows]
    return jsonify({**data, 'progress': progress})


@academy_bp.route('/sandbox/run', methods=['POST'])
@rate_limit(limit=25, window_seconds=300, scope='academy_sandbox')
def run_code():
    data = request.get_json(silent=True) or {}
    code = data.get('code', '')
    challenge_id = data.get('challenge_id', 'two-sum')
    try:
        res = AcademyService.run_python_sandbox(code, challenge_id)
        if res.get('passed') and session.get('user_id'):
            prog = AcademyService.record_completion(session['user_id'], 'dsa', challenge_id, score=100)
            res['progress'] = prog
        return jsonify({'success': True, **res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@academy_bp.route('/assessment/submit', methods=['POST'])
def submit_assessment():
    data = request.get_json(silent=True) or {}
    answers = data.get('answers') or {}
    res = AcademyService.submit_aptitude_assessment(answers, user_id=session.get('user_id'))
    return jsonify({'success': True, **res})


@academy_bp.route('/leaderboard', methods=['GET'])
def leaderboard():
    # Genuine opt-in leaderboard from real completed learning records only
    from ..models import User, db
    rows = (
        db.session.query(User.name, db.func.count(LearningProgress.id).label('completed'), db.func.max(LearningProgress.streak_days).label('streak'))
        .join(LearningProgress, LearningProgress.user_id == User.id)
        .group_by(User.id, User.name)
        .order_by(db.desc('completed'))
        .limit(10)
        .all()
    )
    return jsonify({'leaderboard': [{'name': r[0], 'completed': int(r[1]), 'streak': int(r[2] or 0)} for r in rows]})
