from typing import Any, Dict, List, Optional

from ..models import CareerRoadmap, db
from .job_matcher import JobMatcher


ROLE_SKILL_BENCHMARKS = {
    'Software Engineer': ['Python', 'JavaScript', 'SQL', 'Git', 'REST APIs', 'Docker', 'Unit Testing', 'System Design'],
    'Backend Engineer': ['Python', 'PostgreSQL', 'SQL', 'Redis', 'Docker', 'REST APIs', 'CI/CD', 'System Design', 'Git'],
    'Frontend Engineer': ['JavaScript', 'TypeScript', 'React', 'Tailwind CSS', 'Git', 'Unit Testing', 'REST APIs'],
    'Full-Stack Engineer': ['Python', 'JavaScript', 'TypeScript', 'React', 'PostgreSQL', 'Docker', 'Git', 'REST APIs'],
    'AI Engineer': ['Python', 'PyTorch', 'FastAPI', 'PostgreSQL', 'pgvector', 'Docker', 'Git', 'REST APIs'],
    'Data Analyst': ['Python', 'SQL', 'PostgreSQL', 'Git', 'Excel'],
}

VERIFIED_LEARNING_RESOURCES = {
    'Python': [
        {'title': 'Official Python Tutorial', 'url': 'https://docs.python.org/3/tutorial/', 'cost': 'Free'},
        {'title': 'Harvard CS50P (edX / OCW)', 'url': 'https://cs50.harvard.edu/python/', 'cost': 'Free (Paid Certificate Optional)'},
    ],
    'Docker': [
        {'title': 'Docker Official Getting Started Guide', 'url': 'https://docs.docker.com/get-started/', 'cost': 'Free'},
    ],
    'PostgreSQL': [
        {'title': 'PostgreSQL Official Documentation', 'url': 'https://www.postgresql.org/docs/current/tutorial.html', 'cost': 'Free'},
    ],
    'React': [
        {'title': 'React Official Documentation', 'url': 'https://react.dev/learn', 'cost': 'Free'},
    ],
    'System Design': [
        {'title': 'System Design Primer (GitHub Open Source)', 'url': 'https://github.com/donnemartin/system-design-primer', 'cost': 'Free'},
    ],
    'PyTorch': [
        {'title': 'PyTorch Official Tutorials', 'url': 'https://pytorch.org/tutorials/', 'cost': 'Free'},
    ],
    'TypeScript': [
        {'title': 'TypeScript Official Handbook', 'url': 'https://www.typescriptlang.org/docs/handbook/intro.html', 'cost': 'Free'},
    ],
    'SQL': [
        {'title': 'PostgreSQL SQL Tutorial', 'url': 'https://www.postgresql.org/docs/current/sql.html', 'cost': 'Free'},
    ],
}


class RoadmapService:
    """Skill Gap Analyzer & 30/60/90/180/365-day Career Roadmap Engine (Section 22)."""

    @classmethod
    def analyze_skill_gap(
        cls,
        current_skills: List[str],
        target_role: str = 'Software Engineer',
        job_description: Optional[str] = None,
    ) -> Dict[str, Any]:
        req = list(ROLE_SKILL_BENCHMARKS.get(target_role, ROLE_SKILL_BENCHMARKS['Software Engineer']))
        if job_description and len(job_description.strip()) >= 20:
            for sk in JobMatcher._extract_job_skills(job_description):
                if sk not in req:
                    req.append(sk)

        curr_lower = {s.lower() for s in (current_skills or [])}
        existing = [s for s in req if s.lower() in curr_lower]
        missing = [s for s in req if s.lower() not in curr_lower]
        extra = [s for s in (current_skills or []) if s not in existing]

        resources = []
        for sk in missing[:6]:
            res_list = VERIFIED_LEARNING_RESOURCES.get(sk, [
                {'title': f'{sk} MDN / Official Documentation Search', 'url': 'https://developer.mozilla.org/', 'cost': 'Free'}
            ])
            resources.append({'skill': sk, 'resources': res_list})

        suggested_projects = [
            f'Build a portfolio project integrating {", ".join(missing[:2] or req[:2])} with automated tests and a clear README.',
            f'Deploy an API or web application demonstrating {target_role} architecture and database indexing.',
        ]

        return {
            'target_role': target_role,
            'existing_skills': existing,
            'missing_required_skills': missing,
            'recommended_skills': extra[:6],
            'priority_areas': missing[:4],
            'estimated_learning_hours': len(missing) * 18,
            'suggested_projects': suggested_projects,
            'resources': resources,
        }

    @classmethod
    def generate_roadmap(
        cls,
        target_role: str = 'Software Engineer',
        current_skills: Optional[List[str]] = None,
        horizon: str = '6-month',
        user_id: Optional[int] = None,
        save: bool = False,
    ) -> Dict[str, Any]:
        gap = cls.analyze_skill_gap(current_skills or [], target_role=target_role)
        missing = gap['missing_required_skills'] or ['System Design', 'Testing', 'Cloud Deployment']

        milestones = [
            {
                'id': 'm1',
                'phase': 'Phase 1: Core Foundations',
                'window': 'Weeks 1–2' if horizon in ('30-day', '60-day') else 'Month 1',
                'title': f'Close core skill gaps: {", ".join(missing[:2])}',
                'tasks': [
                    f'Complete official tutorial exercises for {missing[0]}',
                    'Refresh data structures & clean code fundamentals',
                    'Write 10+ unit tests on an existing codebase',
                ],
                'completed': False,
            },
            {
                'id': 'm2',
                'phase': 'Phase 2: Production Project',
                'window': 'Weeks 3–4' if horizon == '30-day' else 'Months 2–3',
                'title': f'Ship an end-to-end {target_role} portfolio project',
                'tasks': [
                    f'Architect and deploy an application using {", ".join((current_skills or ["Python"])[:2] + missing[:1])}',
                    'Document setup, architecture diagram, and API specs in README',
                    'Optimize database queries and security headers',
                ],
                'completed': False,
            },
            {
                'id': 'm3',
                'phase': 'Phase 3: Interview & Application Readiness',
                'window': 'Final Stretch' if horizon in ('30-day', '60-day', '90-day') else 'Months 4–6',
                'title': 'Targeted interviews, ATS optimization & job applications',
                'tasks': [
                    'Complete 5 mock interviews in CareerLense Interview Coach',
                    'Tailor resume versions to 5+ verified job descriptions',
                    'Track applications & follow-ups consistently',
                ],
                'completed': False,
            },
        ]

        data = {
            'target_role': target_role,
            'horizon': horizon,
            'existing_skills': gap['existing_skills'],
            'missing_skills': missing,
            'milestones': milestones,
            'resources': gap['resources'],
            'progress_pct': 0,
        }

        if save and user_id:
            rm = CareerRoadmap(
                user_id=user_id,
                target_role=target_role,
                horizon=horizon,
                existing_skills_json=gap['existing_skills'],
                missing_skills_json=missing,
                milestones_json=milestones,
                resources_json=gap['resources'],
                progress_pct=0,
            )
            db.session.add(rm)
            db.session.commit()
            data['id'] = rm.id

        return data
