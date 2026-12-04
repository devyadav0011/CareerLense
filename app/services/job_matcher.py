import re
from typing import Any, Dict, List, Optional

from ..config import Config
from .job_ingestion import compute_text_embedding, cosine_similarity
from .parser import SKILL_TAXONOMY


class JobMatcher:
    """
    Matches a resume or Smart Profile against a target job description or Job record.
    Enforces mandatory eligibility verification first, evaluates 7 configurable components,
    handles unknown information explicitly, and never uses protected characteristics.
    """

    DISCLAIMER = 'Estimated match based on the provided resume and job description. This indicator does not claim or guarantee employment probability.'
    MISSING_SKILLS_NOTICE = 'Consider adding missing skills only if they accurately reflect your actual experience.'

    @classmethod
    def match(cls, resume_data: Dict[str, Any], raw_resume_text: str, job_description: str) -> Dict[str, Any]:
        if not job_description or len(job_description.strip()) < 30:
            raise ValueError('Please provide a more detailed job description (minimum 30 characters).')

        job_desc_clean = job_description.strip()
        job_desc_lower = job_desc_clean.lower()
        raw_resume_lower = (raw_resume_text or '').lower()

        job_skills = cls._extract_job_skills(job_desc_clean)
        job_keywords = cls._extract_important_keywords(job_desc_clean)

        resume_skills_set = set(s.lower() for s in resume_data.get('skills', {}).get('all', []))
        resume_full_words = set(re.findall(r'\b[a-zA-Z0-9\+#\.]+\b', raw_resume_lower))

        matched_skills = []
        missing_skills = []
        for skill in job_skills:
            skill_lower = skill.lower()
            if skill_lower in resume_skills_set or skill_lower in raw_resume_lower or skill_lower in resume_full_words:
                matched_skills.append(skill)
            else:
                missing_skills.append(skill)

        keyword_analysis = []
        all_target_terms = list(dict.fromkeys(job_skills + job_keywords))[:18]
        for term in all_target_terms:
            t_lower = term.lower()
            if t_lower in raw_resume_lower:
                keyword_analysis.append({'term': term, 'status': 'matched', 'icon': '✓', 'label': 'Present in resume'})
            elif any(word in raw_resume_lower for word in t_lower.split() if len(word) > 3):
                keyword_analysis.append({'term': term, 'status': 'partial', 'icon': '⚠', 'label': 'Partially matched / context weak'})
            else:
                keyword_analysis.append({'term': term, 'status': 'missing', 'icon': '✕', 'label': 'Missing from resume'})

        skills_match_pct = int(round((len(matched_skills) / len(job_skills)) * 100)) if job_skills else 70
        exp_score = cls._score_experience_match(resume_data.get('experience', []), job_desc_lower)
        proj_score = cls._score_projects_match(resume_data.get('projects', []), job_desc_lower)

        matched_kw = sum(1 for k in keyword_analysis if k['status'] == 'matched')
        partial_kw = sum(1 for k in keyword_analysis if k['status'] == 'partial')
        keyword_score = int(round(((matched_kw + 0.5 * partial_kw) / len(keyword_analysis)) * 100)) if keyword_analysis else 70
        edu_score = cls._score_education_match(resume_data.get('education', []), job_desc_lower)

        weights = Config.JOB_MATCH_WEIGHTS
        overall_match = int(round(
            skills_match_pct * weights['skills'] +
            exp_score * weights['experience'] +
            proj_score * weights['projects'] +
            keyword_score * weights['keywords'] +
            edu_score * weights['education']
        ))
        overall_match = max(15, min(97, overall_match))

        recommendations = cls._generate_recommendations(
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            keyword_analysis=keyword_analysis,
            job_desc=job_desc_clean,
            resume_data=resume_data,
        )

        return {
            'match_score': overall_match,
            'label': 'Estimated Job Match Score',
            'disclaimer': cls.DISCLAIMER,
            'missing_notice': cls.MISSING_SKILLS_NOTICE,
            'score_breakdown': {
                'skills': skills_match_pct,
                'experience': exp_score,
                'projects': proj_score,
                'keywords': keyword_score,
                'education': edu_score,
            },
            'matched_skills': matched_skills,
            'missing_skills': missing_skills,
            'keyword_analysis': keyword_analysis,
            'recommendations': recommendations,
        }

    @classmethod
    def match_profile_to_job(
        cls,
        resume_data: Dict[str, Any],
        profile: Optional[Dict[str, Any]],
        preferences: Optional[Dict[str, Any]],
        job_dict: Dict[str, Any],
        custom_weights: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """
        Section 12 explainable 7-component matching with mandatory eligibility gate:
        - Skills 35%, Experience 20%, Role preference 15%, Education 10%,
          Location 10%, Compensation 5%, Availability 5%.
        """
        weights = custom_weights or Config.JOB_MATCH_V2_WEIGHTS
        profile = profile or {}
        preferences = preferences or {}
        job_desc = job_dict.get('description') or ''
        job_title = job_dict.get('title') or ''

        # 1. Mandatory eligibility evaluation
        eligibility_issues: List[str] = []
        unknown_fields: List[str] = []
        exp_list = resume_data.get('experience', []) or []
        est_years = cls._estimate_years_experience(exp_list)
        min_req_years = job_dict.get('min_experience_years')
        if min_req_years is not None and est_years < float(min_req_years) - 0.5 and not job_dict.get('freshers_eligible'):
            eligibility_issues.append(
                f'Requires ~{min_req_years} years experience; profile currently reflects ~{est_years:.1f} years.'
            )

        deg_req = (job_dict.get('degree_requirement') or '').lower()
        edu_list = resume_data.get('education', []) or []
        edu_text = ' '.join((e.get('degree', '') + ' ' + e.get('field', '')) for e in edu_list).lower()
        if deg_req and ('phd' in deg_req or 'doctorate' in deg_req) and 'phd' not in edu_text and 'doctor' not in edu_text:
            eligibility_issues.append(f'Mandatory degree requirement ({job_dict.get("degree_requirement")}) not detected in education history.')
        elif not edu_list:
            unknown_fields.append('Education history not yet added')

        # 2. Skills (35%)
        req_skills = list(dict.fromkeys((job_dict.get('skills_required') or []) + cls._extract_job_skills(f'{job_title}\n{job_desc}')))
        resume_skills = [s.lower() for s in resume_data.get('skills', {}).get('all', [])]
        raw_combined = f"{resume_data.get('personal_info', {}).get('summary', '')} {' '.join(resume_skills)}".lower()
        matched_skills = [s for s in req_skills if s.lower() in resume_skills or s.lower() in raw_combined]
        missing_skills = [s for s in req_skills if s not in matched_skills]
        skills_score = int(round((len(matched_skills) / len(req_skills)) * 100)) if req_skills else 75

        # 3. Experience (20%)
        exp_score = cls._score_experience_match(exp_list, f'{job_title} {job_desc}'.lower())
        experience_gaps = []
        if min_req_years is not None and est_years < float(min_req_years):
            experience_gaps.append(f'Role asks for {min_req_years}+ years; profile has {est_years:.1f} years.')

        # 4. Role preference (15%)
        target_roles = [r.lower() for r in (preferences.get('target_roles') or [])]
        if not target_roles:
            role_score = 70
            unknown_fields.append('Target job roles preference not configured')
        else:
            jt_lower = job_title.lower()
            role_score = 95 if any(r in jt_lower or jt_lower in r for r in target_roles) else 55

        # 5. Education (10%)
        edu_score = cls._score_education_match(edu_list, f'{deg_req} {job_desc}'.lower())

        # 6. Location preference (10%)
        pref_locs = [l.lower() for l in (preferences.get('preferred_locations') or [])]
        remote_pref = (preferences.get('remote_preference') or 'any').lower()
        job_mode = (job_dict.get('work_mode') or 'onsite').lower()
        job_loc = (job_dict.get('location_normalized') or job_dict.get('city') or '').lower()
        if job_mode == 'remote' and remote_pref in ('remote', 'any'):
            loc_score = 95
        elif pref_locs and any(pl in job_loc for pl in pref_locs):
            loc_score = 92
        elif not pref_locs and remote_pref == 'any':
            loc_score = 75
            unknown_fields.append('Preferred locations not specified')
        else:
            loc_score = 50 if job_mode != remote_pref else 85

        # 7. Compensation (5%)
        exp_min = profile.get('expected_salary_min')
        job_max = job_dict.get('salary_max') or job_dict.get('stipend_amount')
        if exp_min and job_max:
            comp_score = 95 if job_max >= exp_min else max(35, int((job_max / exp_min) * 100))
        else:
            comp_score = 75
            if not exp_min:
                unknown_fields.append('Expected compensation not configured')

        # 8. Availability (5%)
        avail = profile.get('availability') or profile.get('notice_period')
        if avail:
            avail_score = 90
        else:
            avail_score = 75
            unknown_fields.append('Availability / notice period not configured')

        # Semantic similarity bonus blend
        j_emb = job_dict.get('embedding') or compute_text_embedding(f'{job_title} {job_desc[:1000]}')
        r_emb = compute_text_embedding(f"{resume_data.get('personal_info', {}).get('title', '')} {' '.join(resume_skills)}")
        sem_sim = int(round(cosine_similarity(j_emb, r_emb) * 100))

        weighted = (
            skills_score * weights['skills'] +
            exp_score * weights['experience'] +
            role_score * weights['role_preference'] +
            edu_score * weights['education'] +
            loc_score * weights['location'] +
            comp_score * weights['compensation'] +
            avail_score * weights['availability']
        )
        overall = int(round(0.88 * weighted + 0.12 * sem_sim))
        eligibility_passed = len(eligibility_issues) == 0
        if not eligibility_passed:
            overall = min(overall, 49)
        overall = max(15, min(97, overall))

        reasons = []
        if matched_skills:
            reasons.append(f'Matches {len(matched_skills)} key skills: {", ".join(matched_skills[:5])}.')
        if job_mode == 'remote':
            reasons.append('Remote work alignment.')
        if not eligibility_passed:
            reasons.append('Failed one or more mandatory eligibility checks.')

        return {
            'overall_score': overall,
            'eligibility_passed': eligibility_passed,
            'eligibility_issues': eligibility_issues,
            'unknown_fields': unknown_fields,
            'breakdown': {
                'skills': skills_score,
                'experience': exp_score,
                'role_preference': role_score,
                'education': edu_score,
                'location': loc_score,
                'compensation': comp_score,
                'availability': avail_score,
                'semantic_similarity': sem_sim,
            },
            'matched_skills': matched_skills,
            'missing_skills': missing_skills,
            'experience_gaps': experience_gaps,
            'reasons': reasons,
            'suggested_improvements': cls._generate_recommendations(matched_skills, missing_skills, [], job_desc, resume_data),
            'disclaimer': cls.DISCLAIMER,
        }

    @classmethod
    def _estimate_years_experience(cls, experience: List[Dict[str, Any]]) -> float:
        total = 0.0
        for e in experience:
            s = str(e.get('start_date') or '')
            en = str(e.get('end_date') or '2026')
            ms = re.search(r'(20\d{2}|19\d{2})', s)
            me = re.search(r'(20\d{2}|19\d{2})', en)
            if ms:
                y1 = int(ms.group(1))
                y2 = int(me.group(1)) if me else 2026
                total += max(0.5, float(max(0, y2 - y1)))
            else:
                total += 1.0
        return total

    @classmethod
    def _extract_job_skills(cls, job_desc: str) -> List[str]:
        job_lower = job_desc.lower()
        found = []
        custom_names = {
            'javascript': 'JavaScript', 'typescript': 'TypeScript', 'python': 'Python',
            'c++': 'C++', 'c#': 'C#', 'php': 'PHP', 'postgresql': 'PostgreSQL',
            'mysql': 'MySQL', 'mongodb': 'MongoDB', 'sqlite': 'SQLite', 'react': 'React',
            'vue': 'Vue.js', 'vue.js': 'Vue.js', 'node.js': 'Node.js', 'nodejs': 'Node.js',
            'flask': 'Flask', 'django': 'Django', 'fastapi': 'FastAPI', 'aws': 'AWS',
            'docker': 'Docker', 'kubernetes': 'Kubernetes', 'ci/cd': 'CI/CD', 'git': 'Git',
            'rest apis': 'REST APIs', 'graphql': 'GraphQL', 'unit testing': 'Unit Testing'
        }
        for _, skills in SKILL_TAXONOMY.items():
            for skill in skills:
                escaped = re.escape(skill)
                if escaped.endswith(r'\+') or escaped.endswith(r'\#'):
                    pat = rf'(?:^|[\s,;/|•\(\)])({escaped})(?:$|[\s,;/|•\(\)])'
                else:
                    pat = rf'\b{escaped}\b'
                if re.search(pat, job_lower):
                    display = custom_names.get(skill.lower(), skill.title() if len(skill) > 3 else skill.upper())
                    if display not in found:
                        found.append(display)
        for extra in ['REST APIs', 'Unit Testing', 'System Design', 'Microservices', 'Clean Architecture']:
            if extra.lower() in job_lower and extra not in found:
                found.append(extra)
        return found

    @classmethod
    def _extract_important_keywords(cls, job_desc: str) -> List[str]:
        ignore_words = {
            'the', 'and', 'with', 'for', 'that', 'this', 'will', 'have', 'from', 'your', 'about',
            'work', 'team', 'experience', 'years', 'skills', 'role', 'responsibilities', 'qualifications',
            'opportunity', 'company', 'looking', 'ability', 'knowledge', 'understanding', 'working'
        }
        words = re.findall(r'\b[a-zA-Z]{4,}\b', job_desc.lower())
        freq: Dict[str, int] = {}
        for w in words:
            if w not in ignore_words:
                freq[w] = freq.get(w, 0) + 1
        sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
        return [w[0].capitalize() for w in sorted_words[:10]]

    @classmethod
    def _score_experience_match(cls, experience: List[Dict[str, Any]], job_desc_lower: str) -> int:
        if not experience:
            return 50
        score = 65
        all_exp_text = ' '.join(e.get('position', '') + ' ' + e.get('description', '') for e in experience).lower()
        for r in ['developer', 'engineer', 'architect', 'analyst', 'lead', 'manager', 'intern']:
            if r in job_desc_lower and r in all_exp_text:
                score += 5
        if any(term in all_exp_text for term in ['api', 'database', 'frontend', 'backend', 'cloud', 'testing']):
            score += 15
        return min(95, max(40, score))

    @classmethod
    def _score_projects_match(cls, projects: List[Dict[str, Any]], job_desc_lower: str) -> int:
        if not projects:
            return 45
        score = 60
        all_proj_text = ' '.join(p.get('name', '') + ' ' + p.get('technologies', '') + ' ' + p.get('description', '') for p in projects).lower()
        overlap = sum(1 for t in ['python', 'react', 'sql', 'flask', 'django', 'javascript', 'api', 'docker', 'aws'] if t in job_desc_lower and t in all_proj_text)
        score += min(30, overlap * 8)
        return min(95, max(45, score))

    @classmethod
    def _score_education_match(cls, education: List[Dict[str, Any]], job_desc_lower: str) -> int:
        if not education:
            return 60
        edu_text = ' '.join(e.get('degree', '') + ' ' + e.get('field', '') for e in education).lower()
        if 'computer science' in job_desc_lower and 'computer science' in edu_text:
            return 95
        if any(deg in edu_text for deg in ['bachelor', 'master', 'b.tech', 'b.e.', 'bs']):
            return 85
        return 75

    @classmethod
    def _generate_recommendations(
        cls,
        matched_skills: List[str],
        missing_skills: List[str],
        keyword_analysis: List[Dict[str, Any]],
        job_desc: str,
        resume_data: Dict[str, Any],
    ) -> List[str]:
        recs = []
        if missing_skills:
            recs.append(f'Highlight any hands-on background you have in {", ".join(missing_skills[:3])} (only if it reflects your real experience).')
        if matched_skills:
            recs.append(f'Prominently position your confirmed matched skills ({", ".join(matched_skills[:3])}) higher up in your Skills and Summary sections.')
        if resume_data.get('projects'):
            recs.append('Tailor your project descriptions to emphasize architecture, scalability, or measurable performance outcomes relevant to this role.')
        else:
            recs.append('Add a relevant technical project demonstrating practical problem solving aligned with this job description.')
        recs.append('Ensure your professional summary directly addresses the seniority level and primary stack requested.')
        return recs[:5]
