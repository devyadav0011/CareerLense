import re
from typing import Any, Dict, List, Optional


PASSIVE_PHRASES = [
    'responsible for', 'worked on', 'helped with', 'assisted in', 'duties included', 'tasked with'
]
STRONG_ACTION_VERBS = [
    'architected', 'engineered', 'spearheaded', 'implemented', 'optimized', 'built',
    'designed', 'deployed', 'automated', 'streamlined', 'reduced', 'increased', 'launched', 'led'
]


class ATSChecker:
    """Analyzes resume text against ATS readability, structure, grammar, and optional JD alignment."""

    DISCLAIMER = 'This is an estimated ATS-style readability indicator, not a guarantee of ATS performance.'

    @classmethod
    def evaluate(
        cls,
        raw_text: str,
        structured_data: Dict[str, Any],
        job_description: Optional[str] = None,
    ) -> Dict[str, Any]:
        checks: List[Dict[str, Any]] = []
        score = 100

        # 1. Standard Headings Check
        detected_sections = structured_data.get('detected_sections', [])
        expected_standard = ['experience', 'education', 'skills', 'projects', 'summary']
        matched_standards = [s for s in expected_standard if s in detected_sections]

        if len(matched_standards) >= 4:
            checks.append({
                'name': 'Standard Section Headings',
                'status': 'passed',
                'icon': '✓',
                'description': f'Recognized standard headings: {", ".join([s.capitalize() for s in matched_standards])}.'
            })
        elif len(matched_standards) >= 2:
            score -= 10
            checks.append({
                'name': 'Standard Section Headings',
                'status': 'warning',
                'icon': '⚠',
                'description': 'Some conventional headings missing or non-standard (use Experience, Education, Skills, Projects).'
            })
        else:
            score -= 25
            checks.append({
                'name': 'Standard Section Headings',
                'status': 'failed',
                'icon': '✕',
                'description': 'Lacks standard headings. ATS parsers rely on canonical section titles to categorize content.'
            })

        # 2. Contact Information Check
        info = structured_data.get('personal_info', {})
        has_email = bool(info.get('email'))
        has_phone = bool(info.get('phone'))
        has_name = bool(info.get('full_name'))

        if has_email and has_phone and has_name:
            checks.append({
                'name': 'Contact Information Detectability',
                'status': 'passed',
                'icon': '✓',
                'description': 'Full name, email address, and phone number cleanly extracted from top header.'
            })
        elif has_email:
            score -= 8
            checks.append({
                'name': 'Contact Information Detectability',
                'status': 'warning',
                'icon': '⚠',
                'description': 'Email found, but phone number or candidate name was not clearly isolated.'
            })
        else:
            score -= 20
            checks.append({
                'name': 'Contact Information Detectability',
                'status': 'failed',
                'icon': '✕',
                'description': 'No contact email detected in plain text. Automated systems require valid contact info.'
            })

        # 3. Text Extractability & Clean Encoding
        non_ascii = [ch for ch in raw_text if ord(ch) > 127 and ch not in ['•', '–', '—', '’', '“', '”', '…']]
        if len(non_ascii) > 20:
            score -= 10
            checks.append({
                'name': 'Character Encoding & Symbols',
                'status': 'warning',
                'icon': '⚠',
                'description': f'Detected {len(non_ascii)} unusual non-ASCII or decorative icon characters that could cause parsing garble.'
            })
        else:
            checks.append({
                'name': 'Character Encoding & Symbols',
                'status': 'passed',
                'icon': '✓',
                'description': 'Text extracted cleanly with UTF-8 compatibility and standard punctuation.'
            })

        # 4. Multi-column / Table Layout Heuristic
        multi_col_lines = [l for l in raw_text.split('\n') if l.count('|') >= 2 or l.count('\t') >= 3]
        if len(multi_col_lines) > 5:
            score -= 8
            checks.append({
                'name': 'Table & Column Complexity',
                'status': 'warning',
                'icon': '⚠',
                'description': 'Complex tables or horizontal multi-column splits detected. Single-column layouts parse reliably.'
            })
        else:
            checks.append({
                'name': 'Table & Column Complexity',
                'status': 'passed',
                'icon': '✓',
                'description': 'Flow-friendly vertical structure without unparseable table nesting.'
            })

        # 5. Length & Word Density
        words = raw_text.split()
        if 300 <= len(words) <= 1200:
            checks.append({
                'name': 'Keyword Density & Word Count',
                'status': 'passed',
                'icon': '✓',
                'description': f'Optimal length ({len(words)} words) provides indexable keywords without stuffing.'
            })
        elif len(words) < 250:
            score -= 15
            checks.append({
                'name': 'Keyword Density & Word Count',
                'status': 'failed',
                'icon': '✕',
                'description': f'Low word count ({len(words)} words). May lack sufficient technical keywords.'
            })
        else:
            score -= 5
            checks.append({
                'name': 'Keyword Density & Word Count',
                'status': 'warning',
                'icon': '⚠',
                'description': f'Word count ({len(words)} words) is high. Consider streamlining descriptions.'
            })

        # 6. Chronological Timeline Parsing
        dates_found = re.findall(r'\b(20\d{2}|19\d{2})\b', raw_text)
        if len(dates_found) >= 3:
            checks.append({
                'name': 'Chronological Timeline Parsing',
                'status': 'passed',
                'icon': '✓',
                'description': 'Standard year representations found for timeline indexing.'
            })
        else:
            score -= 8
            checks.append({
                'name': 'Chronological Timeline Parsing',
                'status': 'warning',
                'icon': '⚠',
                'description': 'Few year milestones identified. Ensure experiences and education include clear date ranges.'
            })

        # 7. Grammar, Passive Voice & Action Verbs
        raw_lower = raw_text.lower()
        passive_hits = [p for p in PASSIVE_PHRASES if p in raw_lower]
        verb_hits = [v for v in STRONG_ACTION_VERBS if re.search(rf'\b{v}\b', raw_lower)]
        grammar_issues = []
        if passive_hits:
            score -= 4
            grammar_issues.append(f'Replace passive wording ({", ".join(passive_hits[:3])}) with strong active verbs.')
        if re.search(r'\b(i|me|my|we|our)\b', raw_lower):
            grammar_issues.append('Avoid first-person pronouns (I, me, my) in resume bullet points.')
        if len(verb_hits) >= 4:
            checks.append({
                'name': 'Action Verbs & Readability',
                'status': 'passed',
                'icon': '✓',
                'description': f'Uses strong action verbs ({", ".join(verb_hits[:4])}).'
            })
        else:
            score -= 5
            checks.append({
                'name': 'Action Verbs & Readability',
                'status': 'warning',
                'icon': '⚠',
                'description': 'Add stronger action verbs at the start of experience and project bullets.'
            })

        # 8. Optional JD Keyword Alignment
        missing_keywords: List[str] = []
        matched_keywords: List[str] = []
        if job_description and len(job_description.strip()) >= 20:
            from .job_matcher import JobMatcher
            jd_skills = JobMatcher._extract_job_skills(job_description)
            for sk in jd_skills:
                if sk.lower() in raw_lower:
                    matched_keywords.append(sk)
                else:
                    missing_keywords.append(sk)
            if missing_keywords:
                checks.append({
                    'name': 'Target Job Keyword Alignment',
                    'status': 'warning',
                    'icon': '⚠',
                    'description': f'Matched {len(matched_keywords)}/{len(jd_skills)} JD skills. Missing: {", ".join(missing_keywords[:5])}.'
                })
            else:
                checks.append({
                    'name': 'Target Job Keyword Alignment',
                    'status': 'passed',
                    'icon': '✓',
                    'description': f'All {len(matched_keywords)} extracted JD skills found in resume.'
                })

        score = max(35, min(98, score))
        avg_words_per_line = round(len(words) / max(1, len([l for l in raw_text.splitlines() if l.strip()])), 1)
        readability_score = max(45, min(96, 92 - int(max(0, avg_words_per_line - 18) * 2) - len(passive_hits) * 4))

        return {
            'ats_score': score,
            'readability_score': readability_score,
            'label': 'Estimated ATS-style Readability Indicator',
            'disclaimer': cls.DISCLAIMER,
            'checks': checks,
            'grammar_issues': grammar_issues,
            'action_verbs_found': verb_hits,
            'matched_keywords': matched_keywords,
            'missing_keywords': missing_keywords,
            'formatting_recommendations': [c['description'] for c in checks if c['status'] != 'passed'],
            'summary': f'Resume scored {score}% for ATS readability. Standard linear formatting and canonical headings improve parse accuracy.'
        }
