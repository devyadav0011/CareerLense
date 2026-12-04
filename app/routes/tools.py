import re
from flask import Blueprint, jsonify, request

from ..services.ats_checker import ATSChecker
from ..services.calculators import CareerCalculators
from ..services.job_matcher import JobMatcher
from ..services.parser import ResumeParser
from ..services.writing_tools import WRITING_TOOL_TYPES, WritingToolsService
from ..utils.security import rate_limit

tools_bp = Blueprint('tools', __name__, url_prefix='/api/tools')


PUBLIC_TOOLS_CATALOG = [
    {'slug': 'ats-checker', 'name': 'Free ATS Resume Checker', 'category': 'Resume', 'url': '/ats-resume-checker', 'description': 'Test resume structure, headings, readability, and ATS extractability.'},
    {'slug': 'resume-builder', 'name': 'Free AI Resume Builder', 'category': 'Resume', 'url': '/resume-builder', 'description': 'Create clean, multi-template resumes with live preview and PDF/DOCX export.'},
    {'slug': 'resume-keyword-checker', 'name': 'Resume Keyword Checker', 'category': 'Resume', 'url': '/tools/resume-keyword-checker', 'description': 'Compare your resume text directly against job description keywords.'},
    {'slug': 'resume-grammar-checker', 'name': 'Resume Grammar & Readability Checker', 'category': 'Resume', 'url': '/tools/resume-grammar-checker', 'description': 'Detect passive phrasing, first-person pronouns, and sentence clarity issues.'},
    {'slug': 'resume-bullet-generator', 'name': 'Resume Bullet Point Generator', 'category': 'Writing', 'url': '/ai-resume-writer', 'description': 'Turn passive task descriptions into active engineering achievement bullets.'},
    {'slug': 'resume-objective-generator', 'name': 'Resume Objective Generator', 'category': 'Writing', 'url': '/tools/resume-objective-generator', 'description': 'Craft targeted career objectives for students, freshers, and career switchers.'},
    {'slug': 'resume-summary-generator', 'name': 'Resume Summary Generator', 'category': 'Writing', 'url': '/tools/resume-summary-generator', 'description': 'Generate crisp 2-3 sentence professional summaries from your background.'},
    {'slug': 'job-description-analyzer', 'name': 'Job Description Analyzer', 'category': 'Jobs', 'url': '/tools/job-description-analyzer', 'description': 'Extract required skills, keywords, and seniority signals from any JD.'},
    {'slug': 'cover-letter-generator', 'name': 'AI Cover Letter Generator', 'category': 'Writing', 'url': '/cover-letter-generator', 'description': 'Draft tailored cover letters in Professional, Concise, or Fresher tones.'},
    {'slug': 'linkedin-headline-generator', 'name': 'LinkedIn Headline Generator', 'category': 'Branding', 'url': '/tools/linkedin-headline-generator', 'description': 'Create searchable LinkedIn headlines highlighting your core skills.'},
    {'slug': 'linkedin-bio-generator', 'name': 'LinkedIn About Bio Generator', 'category': 'Branding', 'url': '/tools/linkedin-bio-generator', 'description': 'Write authentic, readable LinkedIn About sections.'},
    {'slug': 'professional-bio-generator', 'name': 'Professional Bio Generator', 'category': 'Branding', 'url': '/tools/professional-bio-generator', 'description': 'Generate speaker, portfolio, and recruiter-ready professional bios.'},
    {'slug': 'recruiter-email-generator', 'name': 'Recruiter Outreach Email Generator', 'category': 'Outreach', 'url': '/tools/recruiter-email-generator', 'description': 'Draft respectful, high-signal outreach messages to hiring teams.'},
    {'slug': 'internship-application-generator', 'name': 'Internship Application Email Generator', 'category': 'Outreach', 'url': '/tools/internship-application-generator', 'description': 'Write tailored internship cold emails and application notes.'},
    {'slug': 'interview-question-generator', 'name': 'Interview Question Generator', 'category': 'Interviews', 'url': '/interview-preparation', 'description': 'Generate role-specific Technical, HR, Behavioral, and System Design questions.'},
    {'slug': 'interview-answer-practice', 'name': 'Interview Answer Practice', 'category': 'Interviews', 'url': '/interview-preparation', 'description': 'Practice answers and receive structured relevance and clarity feedback.'},
    {'slug': 'salary-hike-calculator', 'name': 'Salary Hike Calculator', 'category': 'Calculators', 'url': '/salary-calculator', 'description': 'Compute percentage hike, absolute jump, and monthly gross delta.'},
    {'slug': 'ctc-to-inhand-estimator', 'name': 'CTC to In-Hand Salary Estimator (India)', 'category': 'Calculators', 'url': '/salary-calculator', 'description': 'Estimate monthly & annual take-home pay under Indian New and Old tax regimes.'},
    {'slug': 'cgpa-to-percentage-calculator', 'name': 'CGPA to Percentage Calculator', 'category': 'Calculators', 'url': '/tools/cgpa-calculator', 'description': 'Convert CGPA to percentage using CBSE/AICTE, VTU, Mumbai Univ, or 4.0 US formulas.'},
    {'slug': 'internship-stipend-calculator', 'name': 'Internship Stipend Calculator', 'category': 'Calculators', 'url': '/tools/stipend-calculator', 'description': 'Calculate total internship earnings and effective hourly compensation.'},
    {'slug': 'notice-period-calculator', 'name': 'Notice Period & Last Working Day Calculator', 'category': 'Calculators', 'url': '/tools/notice-period-calculator', 'description': 'Calculate exact last working day factoring notice days and buyout.'},
    {'slug': 'job-offer-comparison', 'name': 'Job Offer Comparison Tool', 'category': 'Calculators', 'url': '/tools/offer-comparison', 'description': 'Compare multiple offers on base, bonus, equity, and cost-of-living adjustment.'},
    {'slug': 'github-readme-generator', 'name': 'GitHub Profile README Generator', 'category': 'Developer', 'url': '/tools/github-readme-generator', 'description': 'Create clean Markdown profile READMEs highlighting projects and stack.'},
    {'slug': 'portfolio-website-generator', 'name': 'Portfolio Website Generator', 'category': 'Developer', 'url': '/portfolio-builder', 'description': 'Generate a responsive developer portfolio website from your Smart Profile.'},
    {'slug': 'pdf-resume-text-extractor', 'name': 'PDF Resume Text Extractor', 'category': 'Utilities', 'url': '/resume-analyzer', 'description': 'Inspect the exact raw text layer an ATS reads from your PDF or DOCX.'},
    {'slug': 'skill-gap-analyzer', 'name': 'Skill Gap Analyzer', 'category': 'Career', 'url': '/career-roadmap', 'description': 'Benchmark your verified skills against target roles and get free study links.'},
]


@tools_bp.route('/catalog', methods=['GET'])
def catalog():
    return jsonify({'tools': PUBLIC_TOOLS_CATALOG, 'count': len(PUBLIC_TOOLS_CATALOG)})


@tools_bp.route('/calculate/<calc_name>', methods=['POST'])
@rate_limit(limit=80, window_seconds=300, scope='public_tools')
def run_calculator(calc_name: str):
    data = request.get_json(silent=True) or {}
    try:
        if calc_name == 'salary-hike':
            return jsonify({'success': True, 'result': CareerCalculators.salary_hike(float(data['current_ctc']), float(data['new_ctc']))})
        if calc_name == 'ctc-inhand':
            return jsonify({'success': True, 'result': CareerCalculators.ctc_to_inhand_india(
                float(data['annual_ctc']),
                regime=data.get('regime', 'new'),
                employer_pf_annual=float(data.get('employer_pf_annual', 21600)),
                employee_pf_annual=float(data.get('employee_pf_annual', 21600)),
                variable_bonus_pct=float(data.get('variable_bonus_pct', 0)),
            )})
        if calc_name == 'cgpa':
            return jsonify({'success': True, 'result': CareerCalculators.cgpa_to_percentage(float(data['cgpa']), formula=data.get('formula', 'cbse_9_5'))})
        if calc_name == 'stipend':
            return jsonify({'success': True, 'result': CareerCalculators.internship_stipend(
                float(data['monthly_stipend']), int(data['duration_months']), float(data.get('hours_per_week', 40))
            )})
        if calc_name == 'notice-period':
            return jsonify({'success': True, 'result': CareerCalculators.notice_period(
                data['resignation_date'], int(data['notice_days']), int(data.get('buyout_days', 0))
            )})
        if calc_name == 'offer-compare':
            return jsonify({'success': True, 'result': CareerCalculators.compare_offers(data.get('offers', []))})
        return jsonify({'error': f'Unknown calculator: {calc_name}'}), 404
    except (KeyError, ValueError, TypeError) as e:
        return jsonify({'error': f'Invalid calculator input: {str(e)}'}), 400


@tools_bp.route('/text-check', methods=['POST'])
@rate_limit(limit=60, window_seconds=300, scope='public_text_tools')
def text_check():
    data = request.get_json(silent=True) or {}
    tool = data.get('tool', 'keyword-check')
    text = (data.get('text') or '').strip()
    jd = (data.get('job_description') or '').strip()

    if not text and tool != 'jd-analyze':
        return jsonify({'error': 'Please paste text to inspect.'}), 400

    if tool == 'jd-analyze':
        if len(jd) < 20:
            return jsonify({'error': 'Provide a job description (at least 20 characters).'}), 400
        skills = JobMatcher._extract_job_skills(jd)
        keywords = JobMatcher._extract_important_keywords(jd)
        years_req = re.findall(r'(\d+\+?\s*years?)', jd, re.IGNORECASE)
        return jsonify({'success': True, 'skills': skills, 'top_keywords': keywords, 'experience_mentions': years_req[:5]})

    parsed = ResumeParser.parse_text(text)
    ats = ATSChecker.evaluate(text, parsed, job_description=jd or None)
    if tool == 'grammar-check':
        return jsonify({'success': True, 'readability_score': ats['readability_score'], 'grammar_issues': ats['grammar_issues'], 'action_verbs_found': ats['action_verbs_found']})
    return jsonify({'success': True, 'ats': ats, 'skills_detected': parsed.get('skills', {})})


@tools_bp.route('/write', methods=['POST'])
@rate_limit(limit=40, window_seconds=300, scope='public_writer')
def public_write_tool():
    data = request.get_json(silent=True) or {}
    tool_type = data.get('tool_type', 'cover_letter')
    if tool_type not in WRITING_TOOL_TYPES:
        return jsonify({'error': 'Unsupported writing tool.'}), 400
    resume_stub = {
        'personal_info': {'full_name': data.get('name', ''), 'title': data.get('role', '')},
        'skills': {'all': [s.strip() for s in str(data.get('skills', '')).split(',') if s.strip()]},
        'experience': [{'position': data.get('experience', ''), 'company': ''}] if data.get('experience') else [],
    }
    res = WritingToolsService.generate(
        tool_type=tool_type,
        resume_data=resume_stub,
        job_description=data.get('job_description', ''),
        job_title=data.get('job_title', data.get('role', 'Target Role')),
        company_name=data.get('company_name', 'Hiring Team'),
        tone=data.get('tone', 'professional'),
        language=data.get('language', 'en'),
        custom_notes=data.get('custom_notes', ''),
    )
    return jsonify({'success': True, **res})
