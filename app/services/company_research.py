from datetime import datetime, timezone
from typing import Any, Dict, List

from ..models import Company, Job, db
from ..utils.helpers import slugify
from .ai_orchestrator import AIOrchestrator


class CompanyResearchService:
    """Verified company profiles & structured interview prep insights (no fabricated salaries or reviews)."""

    @classmethod
    def get_or_generate_profile(cls, company_name: str, user_id: int | None = None) -> Dict[str, Any]:
        slug = slugify(company_name)
        company = Company.query.filter_by(slug=slug).first()
        active_jobs = Job.query.filter(
            Job.company_name.ilike(f'%{company_name}%'),
            Job.status == 'active',
        ).order_by(Job.posted_at.desc()).limit(10).all()

        if company and company.overview:
            data = company.to_dict()
            data['active_jobs'] = [j.to_dict() for j in active_jobs]
            return data

        # Aggregate skills strictly from active job postings if present
        agg_skills: List[str] = []
        for j in active_jobs:
            for s in (j.skills_required_json or []):
                if s not in agg_skills:
                    agg_skills.append(s)

        overview = (
            f'{company_name} has {len(active_jobs)} active verified opening(s) tracked on CareerLense.'
            if active_jobs
            else f'Company profile for {company_name}. Verify official product announcements and openings directly on their official careers site.'
        )

        interview_topics = [
            'Core domain & data structures / problem solving fundamentals',
            'Architecture & debugging walkthrough of projects from your resume',
            'Collaboration, ownership, and product trade-off discussions',
        ]
        if agg_skills:
            interview_topics.insert(0, f'Practical proficiency in {", ".join(agg_skills[:5])}')

        candidate_questions = [
            'What engineering or product milestones will define success in the first 90 days?',
            'How does the team handle code reviews, testing, and production deployments?',
            'What are the biggest technical challenges the team is solving over the next two quarters?',
        ]

        if not company:
            company = Company(
                name=company_name,
                slug=slug,
                overview=overview,
                required_skills_json=agg_skills[:12],
                interview_topics_json=interview_topics,
                candidate_questions_json=candidate_questions,
                sources_json=[{'source': 'CareerLense Verified Job Postings', 'note': 'Derived only from active tracked postings and candidate preparation frameworks.'}],
                last_researched_at=datetime.now(timezone.utc),
            )
            db.session.add(company)
        else:
            company.overview = overview
            company.required_skills_json = agg_skills[:12]
            company.interview_topics_json = interview_topics
            company.candidate_questions_json = candidate_questions
            company.last_researched_at = datetime.now(timezone.utc)
        db.session.commit()

        data = company.to_dict()
        data['active_jobs'] = [j.to_dict() for j in active_jobs]
        return data
