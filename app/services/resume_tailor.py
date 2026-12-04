import copy
from typing import Any, Dict, List

from .ai_service import AIService
from .job_matcher import JobMatcher


class ResumeTailorService:
    """
    Tailors a user's confirmed resume to a target job description while strictly
    preserving factual integrity (never invents skills, degrees, or employers).
    """

    @classmethod
    def tailor(
        cls,
        resume_data: Dict[str, Any],
        raw_resume_text: str,
        job_description: str,
        job_title: str = 'Target Role',
        user_id: int | None = None,
    ) -> Dict[str, Any]:
        if not job_description or len(job_description.strip()) < 20:
            raise ValueError('Please provide a target job description (minimum 20 characters).')

        match = JobMatcher.match(resume_data, raw_resume_text or '', job_description)
        matched_skills = set(s.lower() for s in match.get('matched_skills', []))
        missing_skills = match.get('missing_skills', [])

        tailored = copy.deepcopy(resume_data)
        changes: List[Dict[str, str]] = []

        # 1. Reorder skills so JD-matched skills appear first (never adding unconfirmed skills!)
        skills_obj = tailored.get('skills', {})
        if isinstance(skills_obj, dict):
            orig_all = list(skills_obj.get('all', []))
            prioritized = [s for s in orig_all if s.lower() in matched_skills]
            others = [s for s in orig_all if s.lower() not in matched_skills]
            new_all = prioritized + others
            if new_all != orig_all and prioritized:
                skills_obj['all'] = new_all
                changes.append({
                    'section': 'Skills',
                    'change': f'Reordered {len(prioritized)} JD-matching skills to the top of your Skills list.',
                })

        # 2. Reorder experience & projects by keyword overlap with JD
        jd_lower = job_description.lower()
        jd_terms = set(t.lower() for t in match.get('matched_skills', []))

        def overlap_score(text: str) -> int:
            tl = (text or '').lower()
            return sum(1 for t in jd_terms if t in tl) + (1 if (job_title or '').lower().split()[0] in tl else 0)

        exps = tailored.get('experience', [])
        if len(exps) > 1:
            sorted_exps = sorted(exps, key=lambda e: overlap_score(f"{e.get('position','')} {e.get('description','')}"), reverse=True)
            if sorted_exps != exps:
                tailored['experience'] = sorted_exps
                changes.append({
                    'section': 'Experience',
                    'change': 'Prioritized experience entries with highest keyword overlap to the target role.',
                })

        projs = tailored.get('projects', [])
        if len(projs) > 1:
            sorted_projs = sorted(projs, key=lambda p: overlap_score(f"{p.get('name','')} {p.get('technologies','')} {p.get('description','')}"), reverse=True)
            if sorted_projs != projs:
                tailored['projects'] = sorted_projs
                changes.append({
                    'section': 'Projects',
                    'change': 'Prioritized technical projects matching the target job stack.',
                })

        # 3. Improve professional summary truthfully
        pi = tailored.get('personal_info', {})
        orig_summary = (pi.get('summary') or '').strip()
        if orig_summary:
            improved_summary = AIService.rewrite_section(
                'Summary', orig_summary, 'ATS-Friendly', job_context=job_description[:1200], user_id=user_id
            )
            if improved_summary and improved_summary != orig_summary:
                pi['summary'] = improved_summary.lstrip('• ').strip()
                changes.append({
                    'section': 'Professional Summary',
                    'before': orig_summary,
                    'after': pi['summary'],
                    'change': 'Refined summary wording to emphasize verified skills aligned with the JD.',
                })

        # 4. Suggest missing skills ONLY for explicit user confirmation
        confirmations = [
            f'Do you have verified hands-on experience with {sk}? (Will NOT be added unless you confirm.)'
            for sk in missing_skills[:8]
        ]

        return {
            'job_title': job_title,
            'original_data': resume_data,
            'tailored_data': tailored,
            'changes': changes,
            'matched_skills': match.get('matched_skills', []),
            'missing_skills_for_confirmation': missing_skills,
            'suggested_confirmations': confirmations,
            'estimated_match_score': match.get('match_score', 0),
            'factual_integrity_notice': 'CareerLense never adds unverified skills, employers, or metrics.',
        }
