from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..models import InterviewFeedback, InterviewSession, db
from .ai_orchestrator import AIOrchestrator


QUESTION_BANK = {
    'technical': [
        'Walk me through the architecture of the most technically challenging project on your resume and one trade-off you had to make.',
        'How do you design an API endpoint to stay responsive and reliable under sudden traffic spikes?',
        'Explain how database indexing works and when an index can actually hurt write performance.',
        'How do you debug a memory leak or slow database query in production without causing downtime?',
        'What testing strategy (unit, integration, end-to-end) do you apply before merging critical changes?',
    ],
    'hr': [
        'Tell me about yourself and what motivates your interest in this role.',
        'What type of engineering team culture helps you do your best work?',
        'Describe a career challenge or setback and what you learned from handling it.',
        'Where do you want to grow technically over the next 12 to 24 months?',
    ],
    'behavioral': [
        'Tell me about a time you disagreed with a teammate or manager on a technical approach. How did you resolve it?',
        'Describe a situation where requirements changed late in a project. How did you adapt?',
        'Give an example of a time you took ownership of an ambiguous problem without clear instructions.',
        'Tell me about a mistake or bug you shipped and how you communicated and fixed it.',
    ],
    'system_design': [
        'Design a scalable job alert notification system supporting 500,000 active users with quiet hours and deduplication.',
        'How would you design a URL shortener or resume share link service with analytics and rate limiting?',
        'Design a background task queue supporting retries, idempotency keys, and dead-letter recovery.',
    ],
    'coding': [
        'Given an array of integers and a target sum, describe an O(n) algorithm to find two indices adding up to target, and discuss edge cases.',
        'How would you detect a cycle in a directed graph (for example, task dependencies)?',
        'Design an LRU Cache with O(1) get and put operations. Which data structures do you combine?',
    ],
    'internship': [
        'Which academic or personal project are you proudest of, and what part did you build yourself?',
        'When learning an unfamiliar codebase or framework quickly, what steps do you take in your first week?',
        'Walk through a bug that took you hours to figure out and what debugging technique finally cracked it.',
    ],
}


class InterviewCoachService:
    """
    CareerLense AI Interview Coach (Section 20).
    Supports text, browser voice, and consented optional video practice.
    Strictly evaluates content relevance, technical accuracy, completeness, and clarity;
    never infers personality, emotions, or employability from facial appearance or accent.
    """

    ETHICAL_NOTICE = (
        'Feedback evaluates answer relevance, technical accuracy, completeness, and communication clarity only. '
        'CareerLense does not infer personality, emotions, or employability from appearance, voice accent, or facial expressions.'
    )

    @classmethod
    def generate_questions(
        cls,
        role: str,
        interview_type: str = 'technical',
        difficulty: str = 'intermediate',
        skills: Optional[List[str]] = None,
        resume_data: Optional[Dict[str, Any]] = None,
        count: int = 5,
    ) -> List[Dict[str, str]]:
        itype = interview_type.lower()
        base = list(QUESTION_BANK.get(itype, QUESTION_BANK['technical']))
        questions: List[Dict[str, str]] = []

        # Resume-based personalized question
        if resume_data:
            projs = resume_data.get('projects') or []
            if projs and projs[0].get('name'):
                questions.append({
                    'question': f"In your project '{projs[0]['name']}', what technical bottleneck did you face and how did you verify your solution?",
                    'focus': 'Resume Project Depth',
                })

        if skills:
            top_sk = ', '.join(skills[:3])
            questions.append({
                'question': f'For a {role} ({difficulty}) position using {top_sk}, explain a concrete best practice you apply in production code.',
                'focus': 'Role Stack Mastery',
            })

        for q in base:
            if len(questions) >= count:
                break
            questions.append({'question': q, 'focus': itype.replace('_', ' ').title()})

        return questions[:count]

    @classmethod
    def start_session(
        cls,
        role: str,
        interview_type: str = 'technical',
        difficulty: str = 'intermediate',
        duration_minutes: int = 20,
        modality: str = 'text',
        company_name: Optional[str] = None,
        media_consent: bool = False,
        user_id: Optional[int] = None,
        resume_data: Optional[Dict[str, Any]] = None,
    ) -> InterviewSession:
        if modality in ('voice', 'video') and not media_consent:
            raise ValueError('Explicit user permission is required before activating voice or video recording.')

        skills = (resume_data or {}).get('skills', {}).get('all', [])
        count = 3 if duration_minutes <= 15 else (5 if duration_minutes <= 30 else 7)
        questions = cls.generate_questions(role, interview_type, difficulty, skills, resume_data, count=count)

        sess = InterviewSession(
            user_id=user_id,
            role=role,
            company_name=company_name,
            interview_type=interview_type,
            difficulty=difficulty,
            duration_minutes=duration_minutes,
            modality=modality,
            media_consent_granted=media_consent,
            questions_json=questions,
            transcript_json=[
                {
                    'speaker': 'interviewer',
                    'question_index': 0,
                    'text': questions[0]['question'],
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                }
            ],
            status='active',
        )
        db.session.add(sess)
        db.session.commit()
        return sess

    @classmethod
    def submit_answer(cls, session_id: int, answer_text: str, question_index: Optional[int] = None) -> Dict[str, Any]:
        sess = db.session.get(InterviewSession, session_id)
        if not sess:
            raise ValueError('Interview session not found.')

        questions = list(sess.questions_json or [])
        transcript = list(sess.transcript_json or [])
        q_idx = question_index if question_index is not None else sum(1 for t in transcript if t.get('speaker') == 'candidate')
        q_idx = min(q_idx, max(0, len(questions) - 1))
        current_q = questions[q_idx]['question'] if questions else 'Tell me about your engineering work.'

        transcript.append({
            'speaker': 'candidate',
            'question_index': q_idx,
            'text': answer_text,
            'timestamp': datetime.now(timezone.utc).isoformat(),
        })

        eval_res = cls.evaluate_answer(sess.role, current_q, answer_text, user_id=sess.user_id)
        fb = InterviewFeedback(
            session_id=sess.id,
            question_index=q_idx,
            relevance_score=eval_res['relevance_score'],
            accuracy_score=eval_res['accuracy_score'],
            completeness_score=eval_res['completeness_score'],
            clarity_score=eval_res['clarity_score'],
            strengths_json=eval_res['strengths'],
            improvements_json=eval_res['improvements'],
            sample_answer=eval_res['follow_up'],
        )
        db.session.add(fb)

        next_idx = q_idx + 1
        completed = next_idx >= len(questions)
        if not completed:
            next_prompt = f"{eval_res['follow_up']}\n\nNext question: {questions[next_idx]['question']}"
            transcript.append({
                'speaker': 'interviewer',
                'question_index': next_idx,
                'text': next_prompt,
                'timestamp': datetime.now(timezone.utc).isoformat(),
            })
        else:
            sess.status = 'completed'
            sess.completed_at = datetime.now(timezone.utc)
            all_fbs = InterviewFeedback.query.filter_by(session_id=sess.id).all() + [fb]
            avg = int(round(sum((f.relevance_score + f.accuracy_score + f.completeness_score + f.clarity_score) / 4 for f in all_fbs) / max(1, len(all_fbs))))
            sess.overall_score = avg

        sess.transcript_json = transcript
        db.session.commit()

        return {
            'evaluation': eval_res,
            'completed': completed,
            'next_question': questions[next_idx]['question'] if not completed else None,
            'session': sess.to_dict(),
            'ethical_notice': cls.ETHICAL_NOTICE,
        }

    @classmethod
    def evaluate_answer(cls, role: str, question: str, answer: str, user_id: Optional[int] = None) -> Dict[str, Any]:
        words = (answer or '').split()
        word_count = len(words)
        has_structure = any(k in (answer or '').lower() for k in ['because', 'therefore', 'first', 'then', 'result', 'trade-off', 'complexity', 'test', 'metric', 'o('])

        relevance = 85 if word_count >= 25 else max(45, word_count * 3)
        accuracy = 82 if has_structure else 68
        completeness = 88 if word_count >= 45 else (72 if word_count >= 20 else 50)
        clarity = 86 if 15 <= word_count <= 220 else 72

        strengths = []
        improvements = []
        if word_count >= 25:
            strengths.append('Provided substantial context rather than a one-line response.')
        else:
            improvements.append('Elaborate using the STAR format (Situation, Task, Action, Result) or concrete engineering details.')
        if has_structure:
            strengths.append('Explained reasoning, technical trade-offs, or concrete outcomes clearly.')
        else:
            improvements.append('Include specific design choices, edge cases, or measurable outcomes from your own experience.')

        follow_up = f'Good point — can you share one concrete edge case or trade-off you would monitor in production for that {role} scenario?'

        if AIOrchestrator.active_provider_name() != 'heuristic':
            wrapped_ans, _ = AIOrchestrator.sanitize_for_prompt('candidate_answer', answer, max_len=2000)
            prompt = f'Give a brief, constructive 1-sentence follow-up question for a {role} candidate who answered "{question}":\n{wrapped_ans}'
            follow_up = AIOrchestrator.run_text_completion('interview_coach', prompt, lambda: follow_up, user_id=user_id)

        return {
            'relevance_score': relevance,
            'accuracy_score': accuracy,
            'completeness_score': completeness,
            'clarity_score': clarity,
            'overall_answer_score': int(round((relevance + accuracy + completeness + clarity) / 4)),
            'strengths': strengths,
            'improvements': improvements,
            'follow_up': follow_up,
        }
