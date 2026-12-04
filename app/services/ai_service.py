import json
import re
from typing import Any, Dict, List, Optional

from ..config import Config
from .ai_orchestrator import AIOrchestrator, ResumeAnalysisSchema


class BaseAIProvider:
    def analyze_resume(self, structured_data: Dict[str, Any], raw_text: str) -> Dict[str, Any]:
        raise NotImplementedError

    def rewrite_section(self, section: str, content: str, mode: str, job_context: Optional[str] = None) -> str:
        raise NotImplementedError

    def chat_assistant(self, message: str, resume_context: Optional[Dict[str, Any]] = None, job_context: Optional[str] = None) -> str:
        raise NotImplementedError


class HeuristicFallbackProvider(BaseAIProvider):
    """Deterministic, zero-hallucination AI engine providing grounded career guidance."""

    def analyze_resume(self, structured_data: Dict[str, Any], raw_text: str) -> Dict[str, Any]:
        from .scorer import ResumeScorer
        score_res = ResumeScorer.calculate_score(structured_data, raw_text)

        ats_issues = []
        if len(structured_data.get('skills', {}).get('all', [])) < 6:
            ats_issues.append('Low keyword volume may reduce ATS semantic discovery.')
        if not structured_data.get('personal_info', {}).get('email'):
            ats_issues.append('Missing or unparsed email header.')
        if not ats_issues:
            ats_issues.append('Header structure and standard typography are ATS-friendly.')

        formatted_suggestions = []
        for s in score_res['suggestions']:
            formatted_suggestions.append({
                'section': s.get('section', 'General'),
                'problem': s.get('issue', ''),
                'why_it_matters': s.get('reason', ''),
                'recommendation': s.get('recommendation', ''),
                'example_improvement': s.get('example_improvement', '')
            })

        return {
            'overall_score': score_res['overall_score'],
            'section_scores': score_res['section_scores'],
            'strengths': score_res['strengths'][:4],
            'weaknesses': score_res['weaknesses'][:4],
            'missing_items': score_res['missing_items'][:4],
            'suggestions': formatted_suggestions[:6],
            'ats_style_issues': ats_issues
        }

    def rewrite_section(self, section: str, content: str, mode: str, job_context: Optional[str] = None) -> str:
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        rewritten_lines = []

        action_starters = {
            'Professional': ['Engineered', 'Spearheaded', 'Orchestrated', 'Delivered', 'Implemented'],
            'Concise': ['Built', 'Developed', 'Maintained', 'Deployed', 'Optimized'],
            'Technical': ['Architected full-stack implementation of', 'Engineered resilient architecture for', 'Designed and benchmarked', 'Implemented RESTful APIs and schemas for'],
            'Entry-Level': ['Designed and implemented', 'Applied core concepts to build', 'Collaborated on developing', 'Constructed modular solution for'],
            'Impact-Focused': ['Optimized core workflow to accelerate', 'Engineered high-performance solution for', 'Streamlined system pipeline, improving throughput for'],
            'ATS-Friendly': ['Developed and maintained', 'Collaborated across teams to engineer', 'Implemented software features using standard patterns for']
        }
        starters = action_starters.get(mode, action_starters['Professional'])

        for i, line in enumerate(lines):
            starter = starters[i % len(starters)]
            clean_l = re.sub(r'^(?:was responsible for|helped to|worked on|did|created|built|developed)\s+', '', line, flags=re.IGNORECASE)
            clean_l = clean_l.lstrip('•-* 0123456789.)').strip()
            if not clean_l:
                continue

            if mode == 'Concise':
                clean_l = re.sub(r'\b(in order to|as well as|very|really|basically)\b', '', clean_l, flags=re.IGNORECASE).strip()
                rewritten_lines.append(f'• {starter} {clean_l}.')
            elif mode == 'Impact-Focused':
                rewritten_lines.append(f'• {starter} {clean_l} (add measurable result if you have one, e.g., latency, users, or throughput).')
            elif mode == 'Technical':
                rewritten_lines.append(f'• {starter} {clean_l} with focus on modularity, reliability, and maintainability.')
            else:
                rewritten_lines.append(f'• {starter} {clean_l}.')

        return '\n'.join(rewritten_lines) if rewritten_lines else f'• {starters[0]} {content}.'

    def chat_assistant(self, message: str, resume_context: Optional[Dict[str, Any]] = None, job_context: Optional[str] = None) -> str:
        msg_lower = message.lower()
        skills = resume_context.get('skills', {}).get('all', []) if resume_context else []
        name = resume_context.get('personal_info', {}).get('full_name', 'there') if resume_context else 'there'

        if 'weak' in msg_lower or 'improve my resume' in msg_lower or 'suggestions' in msg_lower:
            return (
                f'Hello {name}! Based on your current resume evaluation, here are key areas to boost:\n\n'
                '1. **Quantifiable Impact**: Wherever possible, add measurable outcomes (e.g., latency reduction, users served, features shipped). *Never fabricate numbers.*\n'
                '2. **Strong Action Verbs**: Begin every bullet point with strong active verbs like *Engineered, Spearheaded, Architected, Streamlined*.\n'
                '3. **Skill Organization**: Group technical skills into distinct categories (Languages, Frameworks, Databases, Cloud, Tools).'
            )
        elif 'project' in msg_lower:
            return (
                'To make your **Projects** stand out:\n\n'
                '- State the **problem** and **technical architecture**.\n'
                '- Explicitly list the **tech stack** and include links to public GitHub repositories or live demos.\n'
                '- Describe key engineering decisions (caching, auth, testing, deployment) rather than generic feature lists.'
            )
        elif 'summary' in msg_lower:
            skills_str = ', '.join(skills[:4]) if skills else 'modern software technologies'
            return (
                'A high-impact **Professional Summary** works best in 2–3 sentences:\n\n'
                f'1. **Focus**: Role specialization using {skills_str}.\n'
                '2. **Core Competency**: End-to-end delivery, API/system design, or measurable outcomes from your verified work.\n'
                '3. **Goal**: Clear target role aligned with the positions you are pursuing.'
            )
        elif 'match' in msg_lower or 'job' in msg_lower or 'internship' in msg_lower:
            return (
                'To find and match with the right opportunities:\n\n'
                '1. Use **Explore Jobs** (`/jobs`) or **Internships** (`/internships`) with semantic search.\n'
                '2. Check your **AI Compatibility Breakdown** to see matched skills and genuine missing requirements.\n'
                '3. Use **Resume Tailor** to reorder and highlight your authentic matching experience before applying.'
            )
        elif 'interview' in msg_lower:
            return (
                'Ready to practice for your interview? Launch **AI Interview Coach** (`/interview-coach`) to run a Technical, HR, Behavioral, Coding, or System Design session tailored to your resume.'
            )
        elif 'roadmap' in msg_lower or 'skill gap' in msg_lower:
            return (
                'Open **Skill Gap Analyzer & Career Roadmap** (`/career-roadmap`) to benchmark your current skills against your target role and generate a 30-day to 1-year milestone plan.'
            )
        return (
            f"Hello {name}! I'm **CareerLense AI Agent**. I can help you find matching jobs & paid internships, evaluate or tailor your resume, draft cover letters, check pending applications, build a career roadmap, or run mock interviews.\n\n"
            'Try asking:\n'
            "- *'Find paid AI engineering internships'*\n"
            "- *'What is weak in my resume?'*\n"
            "- *'Show my pending applications'*\n"
            "- *'Create a 6-month career roadmap for Backend Engineer'*"
        )


class CareerAgentService:
    """
    Tool-calling CareerLense AI Agent (Section 9).
    Enforces authorization boundaries, untrusted-input wrapping, audit logging,
    and confirmation prompts for consequential actions.
    """

    TOOLS_CATALOG = [
        'search_jobs',
        'analyze_resume',
        'analyze_job_description',
        'identify_missing_skills',
        'generate_cover_letter',
        'create_career_roadmap',
        'research_company',
        'compare_offers',
        'get_pending_applications',
        'prepare_follow_up_email',
        'prepare_interview_questions',
    ]

    @classmethod
    def run_agent(
        cls,
        message: str,
        user_id: Optional[int] = None,
        resume_context: Optional[Dict[str, Any]] = None,
        job_context: Optional[str] = None,
        confirmed_action: Optional[str] = None,
    ) -> Dict[str, Any]:
        msg_lower = message.lower()
        tool_calls: List[Dict[str, Any]] = []
        structured_cards: List[Dict[str, Any]] = []
        requires_confirmation = None

        # Detect intent & execute safe read/analysis tools automatically
        if any(k in msg_lower for k in ['pending application', 'my application', 'application status', 'follow-up', 'follow up']):
            apps_data = cls._tool_get_applications(user_id)
            tool_calls.append({'tool': 'get_pending_applications', 'status': 'executed', 'count': len(apps_data)})
            if apps_data:
                structured_cards.append({
                    'type': 'applications',
                    'title': 'Your Recent & Pending Applications',
                    'items': apps_data[:5],
                })
            if 'follow' in msg_lower:
                draft = cls._tool_prepare_followup(resume_context, apps_data[0] if apps_data else None)
                tool_calls.append({'tool': 'prepare_follow_up_email', 'status': 'drafted'})
                structured_cards.append({'type': 'draft', 'title': 'Follow-Up Email Draft (Review Before Sending)', 'content': draft})

        elif any(k in msg_lower for k in ['find ', 'internship', 'remote ', 'jobs matching', 'recent job', 'recently published']):
            jobs_found = cls._tool_search_jobs(message, resume_context)
            tool_calls.append({'tool': 'search_jobs', 'status': 'executed', 'count': len(jobs_found)})
            structured_cards.append({
                'type': 'jobs',
                'title': 'Matching Opportunities Found',
                'items': jobs_found,
            })

        elif any(k in msg_lower for k in ['cover letter', 'draft cover']):
            if not confirmed_action:
                requires_confirmation = {
                    'action': 'save_cover_letter',
                    'label': 'Generate & optionally save cover letter to your library',
                }
            letter = cls._tool_generate_cover_letter(resume_context, job_context, message)
            tool_calls.append({'tool': 'generate_cover_letter', 'status': 'executed'})
            structured_cards.append({'type': 'draft', 'title': 'Tailored Cover Letter Draft', 'content': letter})

        elif any(k in msg_lower for k in ['roadmap', '6-month', 'six-month', '30-day', '90-day', 'career plan']):
            roadmap = cls._tool_roadmap(message, resume_context)
            tool_calls.append({'tool': 'create_career_roadmap', 'status': 'executed'})
            structured_cards.append({'type': 'roadmap', 'title': f"Career Roadmap: {roadmap['target_role']}", 'data': roadmap})

        elif any(k in msg_lower for k in ['missing skill', 'skill gap']):
            gap = cls._tool_skill_gap(resume_context, job_context, message)
            tool_calls.append({'tool': 'identify_missing_skills', 'status': 'executed'})
            structured_cards.append({'type': 'skill_gap', 'title': 'Skill Gap Analysis', 'data': gap})

        elif any(k in msg_lower for k in ['compare', 'offer']):
            tool_calls.append({'tool': 'compare_offers', 'status': 'executed'})
            structured_cards.append({
                'type': 'link',
                'title': 'Interactive Offer Comparison Tool',
                'url': '/tools/offer-comparison',
                'description': 'Compare base CTC, variable, ESOPs, benefits, location COL, and growth side-by-side.',
            })

        elif any(k in msg_lower for k in ['research', 'company']):
            comp = cls._tool_company_research(message)
            tool_calls.append({'tool': 'research_company', 'status': 'executed'})
            structured_cards.append({'type': 'company', 'title': 'Company Research Summary', 'data': comp})

        elif any(k in msg_lower for k in ['interview', 'prepare me']):
            qs = cls._tool_interview_questions(message, resume_context)
            tool_calls.append({'tool': 'prepare_interview_questions', 'status': 'executed'})
            structured_cards.append({'type': 'questions', 'title': 'Targeted Interview Practice Questions', 'items': qs})

        elif any(k in msg_lower for k in ['analyze this job', 'job description', 'jd']) and job_context:
            tool_calls.append({'tool': 'analyze_job_description', 'status': 'executed'})

        elif any(k in msg_lower for k in ['improve my resume', 'analyze my resume', 'weak']):
            if resume_context:
                from .scorer import ResumeScorer
                score_res = ResumeScorer.calculate_score(resume_context, json.dumps(resume_context))
                tool_calls.append({'tool': 'analyze_resume', 'status': 'executed'})
                structured_cards.append({
                    'type': 'score',
                    'title': f"Estimated Resume Score: {score_res['overall_score']}/100",
                    'strengths': score_res['strengths'][:3],
                    'weaknesses': score_res['weaknesses'][:3],
                })

        # Compose final grounded textual reply
        reply = AIService.chat_assistant(message, resume_context=resume_context, job_context=job_context, user_id=user_id)
        if structured_cards and tool_calls:
            names = ', '.join(t['tool'] for t in tool_calls)
            reply = f'{reply}\n\n*(Agent tools used: {names})*'

        # Audit log
        cls._audit_agent_call(user_id, message, tool_calls)

        return {
            'reply': reply,
            'tool_calls': tool_calls,
            'cards': structured_cards,
            'requires_confirmation': requires_confirmation,
        }

    @classmethod
    def _tool_search_jobs(cls, query: str, resume_context: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        try:
            from ..models import Job
            q = Job.query.filter_by(status='active')
            ql = query.lower()
            if 'internship' in ql:
                q = q.filter(Job.category.in_(['internship', 'paid_internship']))
            if 'paid' in ql:
                q = q.filter(Job.is_paid.is_(True))
            if 'remote' in ql:
                q = q.filter(Job.work_mode == 'remote')
            jobs = q.order_by(Job.posted_at.desc()).limit(25).all()
            keywords = [w for w in re.findall(r'[a-zA-Z0-9\+#]+', ql) if len(w) > 2 and w not in {'find', 'jobs', 'paid', 'remote', 'internship', 'internships', 'matching', 'with', 'for'}]
            scored = []
            for j in jobs:
                hay = f'{j.title} {j.company_name} {j.description} {" ".join(j.skills_required_json or [])}'.lower()
                hits = sum(1 for kw in keywords if kw in hay)
                if not keywords or hits > 0:
                    scored.append((hits, j))
            scored.sort(key=lambda x: x[0], reverse=True)
            out = []
            for _, j in (scored[:5] if scored else [(0, j) for j in jobs[:5]]):
                out.append({
                    'id': j.id,
                    'slug': j.slug,
                    'title': j.title,
                    'company': j.company_name,
                    'work_mode': j.work_mode,
                    'location': j.location_normalized or j.city or 'Remote',
                    'url': f'/jobs/{j.slug}',
                })
            return out
        except Exception:
            return []

    @classmethod
    def _tool_get_applications(cls, user_id: Optional[int]) -> List[Dict[str, Any]]:
        if not user_id:
            return []
        try:
            from ..models import Application
            apps = Application.query.filter_by(user_id=user_id).order_by(Application.updated_at.desc()).limit(10).all()
            return [
                {
                    'id': a.id,
                    'job_title': a.job_title,
                    'company_name': a.company_name,
                    'state': a.state,
                    'kanban_column': a.kanban_column,
                    'submitted_at': a.submitted_at.isoformat() if a.submitted_at else None,
                }
                for a in apps
            ]
        except Exception:
            return []

    @classmethod
    def _tool_generate_cover_letter(cls, resume_context: Optional[Dict[str, Any]], job_context: Optional[str], message: str) -> str:
        from .writing_tools import WritingToolsService
        return WritingToolsService.generate(
            tool_type='cover_letter',
            resume_data=resume_context or {},
            job_description=job_context or message,
            tone='professional',
            language='en',
        )['content']

    @classmethod
    def _tool_prepare_followup(cls, resume_context: Optional[Dict[str, Any]], app_item: Optional[Dict[str, Any]]) -> str:
        from .writing_tools import WritingToolsService
        return WritingToolsService.generate(
            tool_type='follow_up_email',
            resume_data=resume_context or {},
            job_title=(app_item or {}).get('job_title', 'Target Role'),
            company_name=(app_item or {}).get('company_name', 'Hiring Team'),
            tone='professional',
        )['content']

    @classmethod
    def _tool_roadmap(cls, message: str, resume_context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        from .roadmap_service import RoadmapService
        horizon = '6-month'
        for h in ['30-day', '60-day', '90-day', '1-year']:
            if h in message.lower():
                horizon = h
        role = 'Software Engineer'
        for candidate in ['AI Engineer', 'Data Scientist', 'Backend Engineer', 'Frontend Engineer', 'Full-Stack Engineer', 'DevOps Engineer']:
            if candidate.lower() in message.lower():
                role = candidate
                break
        skills = (resume_context or {}).get('skills', {}).get('all', [])
        return RoadmapService.generate_roadmap(target_role=role, current_skills=skills, horizon=horizon)

    @classmethod
    def _tool_skill_gap(cls, resume_context: Optional[Dict[str, Any]], job_context: Optional[str], message: str) -> Dict[str, Any]:
        from .roadmap_service import RoadmapService
        skills = (resume_context or {}).get('skills', {}).get('all', [])
        role = 'Software Engineer'
        for candidate in ['AI Engineer', 'Backend Engineer', 'Frontend Engineer', 'Full-Stack Engineer', 'Data Analyst']:
            if candidate.lower() in message.lower():
                role = candidate
                break
        return RoadmapService.analyze_skill_gap(current_skills=skills, target_role=role, job_description=job_context)

    @classmethod
    def _tool_company_research(cls, message: str) -> Dict[str, Any]:
        try:
            from ..models import Company
            companies = Company.query.limit(20).all()
            for c in companies:
                if c.name.lower() in message.lower():
                    return c.to_dict()
        except Exception:
            pass
        return {
            'note': 'Visit /companies to browse verified company research profiles or generate a structured company research brief.',
            'url': '/companies',
        }

    @classmethod
    def _tool_interview_questions(cls, message: str, resume_context: Optional[Dict[str, Any]]) -> List[str]:
        from .interview_coach import InterviewCoachService
        skills = (resume_context or {}).get('skills', {}).get('all', [])
        return [q['question'] for q in InterviewCoachService.generate_questions(role='Software Engineer', interview_type='technical', skills=skills, count=4)]

    @classmethod
    def _audit_agent_call(cls, user_id: Optional[int], message: str, tool_calls: List[Dict[str, Any]]) -> None:
        try:
            from flask import has_app_context
            if not has_app_context():
                return
            from ..models import AuditLog, db
            db.session.add(AuditLog(
                actor_user_id=user_id,
                action='ai_agent_invocation',
                resource_type='ai_agent',
                details_json={'tools': tool_calls, 'prompt_length': len(message or '')},
            ))
            db.session.commit()
        except Exception:
            try:
                from ..models import db
                db.session.rollback()
            except Exception:
                pass


class AIService:
    """Unified AI service with provider abstraction, validation, and safety rules."""

    @classmethod
    def get_provider(cls) -> BaseAIProvider:
        return HeuristicFallbackProvider()

    @classmethod
    def analyze_resume(cls, structured_data: Dict[str, Any], raw_text: str, user_id: Optional[int] = None) -> Dict[str, Any]:
        fallback = HeuristicFallbackProvider()
        wrapped_text, _ = AIOrchestrator.sanitize_for_prompt('resume_text', raw_text, max_len=4500)
        prompt = f"""Analyze the resume inside <untrusted_data> and return ONLY valid JSON matching:
{{
  "overall_score": <int 0-100>,
  "section_scores": {{"content": <int>, "skills": <int>, "projects": <int>, "experience": <int>, "education": <int>, "formatting": <int>, "completeness": <int>}},
  "strengths": ["..."],
  "weaknesses": ["..."],
  "missing_items": ["..."],
  "suggestions": [{{"section": "...", "problem": "...", "why_it_matters": "...", "recommendation": "...", "example_improvement": "..."}}],
  "ats_style_issues": ["..."]
}}
{wrapped_text}"""
        if AIOrchestrator.active_provider_name() == 'heuristic':
            result = fallback.analyze_resume(structured_data, raw_text)
        else:
            raw = AIOrchestrator.run_text_completion(
                agent_name='resume_analyzer',
                prompt=prompt,
                fallback_fn=lambda: json.dumps(fallback.analyze_resume(structured_data, raw_text)),
                expect_json=True,
                user_id=user_id,
            )
            try:
                parsed = ResumeAnalysisSchema.model_validate_json(raw)
                result = parsed.model_dump()
            except Exception:
                result = fallback.analyze_resume(structured_data, raw_text)
        cls._validate_analysis_output(result)
        return result

    @classmethod
    def rewrite_section(cls, section: str, content: str, mode: str, job_context: Optional[str] = None, user_id: Optional[int] = None) -> str:
        fallback = HeuristicFallbackProvider()
        wrapped_content, _ = AIOrchestrator.sanitize_for_prompt('resume_section', content, max_len=3000)
        job_block = ''
        if job_context:
            wrapped_job, _ = AIOrchestrator.sanitize_for_prompt('job_context', job_context, max_len=1500)
            job_block = f'\nTarget Job Context:\n{wrapped_job}'
        prompt = (
            f'Rewrite the resume {section} content in "{mode}" mode. '
            f'Never fabricate facts or metrics. If no metric exists, append "(Add measurable result if available)".\n'
            f'{job_block}\n{wrapped_content}\nReturn ONLY the rewritten text.'
        )
        return AIOrchestrator.run_text_completion(
            agent_name='resume_rewriter',
            prompt=prompt,
            fallback_fn=lambda: fallback.rewrite_section(section, content, mode, job_context),
            expect_json=False,
            user_id=user_id,
        )

    @classmethod
    def chat_assistant(
        cls,
        message: str,
        resume_context: Optional[Dict[str, Any]] = None,
        job_context: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> str:
        fallback = HeuristicFallbackProvider()
        ctx_parts = []
        if resume_context:
            wrapped_res, _ = AIOrchestrator.sanitize_for_prompt('resume_context', json.dumps(resume_context), max_len=2500)
            ctx_parts.append(wrapped_res)
        if job_context:
            wrapped_job, _ = AIOrchestrator.sanitize_for_prompt('job_context', job_context, max_len=1500)
            ctx_parts.append(wrapped_job)
        ctx_str = '\n'.join(ctx_parts)
        prompt = f'User Question: {message}\n{ctx_str}\nProvide a concise, truthful, practical career answer.'
        return AIOrchestrator.run_text_completion(
            agent_name='career_chat',
            prompt=prompt,
            fallback_fn=lambda: fallback.chat_assistant(message, resume_context, job_context),
            expect_json=False,
            user_id=user_id,
        )

    @classmethod
    def _validate_analysis_output(cls, data: Dict[str, Any]) -> None:
        required_keys = ['overall_score', 'section_scores', 'strengths', 'weaknesses', 'suggestions']
        for k in required_keys:
            if k not in data:
                raise ValueError(f'AI response missing required field: {k}')
        if not isinstance(data['overall_score'], (int, float)):
            data['overall_score'] = 75
        data['overall_score'] = int(round(data['overall_score']))
