from typing import Any, Dict, Optional

from .ai_orchestrator import AIOrchestrator


WRITING_TOOL_TYPES = {
    'cover_letter': 'Cover Letter',
    'internship_application_email': 'Internship Application Email',
    'recruiter_outreach': 'Recruiter Outreach Message',
    'linkedin_message': 'LinkedIn Connection / InMail Message',
    'follow_up_email': 'Application Follow-Up Email',
    'professional_summary': 'Professional Summary',
    'resume_objective': 'Resume Objective',
    'professional_bio': 'Professional Bio',
    'recommendation_request': 'Recommendation Request Email',
    'thank_you_email': 'Interview Thank-You Email',
    'resignation_letter': 'Resignation Letter',
    'salary_negotiation': 'Salary Negotiation Message',
    'linkedin_headline': 'LinkedIn Headline',
    'linkedin_bio': 'LinkedIn About Bio',
    'github_readme': 'GitHub Profile README',
}


class WritingToolsService:
    """Generates grounded, factual career communications across 15 formats & EN/HI/Hinglish."""

    @classmethod
    def generate(
        cls,
        tool_type: str,
        resume_data: Dict[str, Any],
        job_description: str = '',
        job_title: str = 'Target Role',
        company_name: str = 'Hiring Team',
        tone: str = 'professional',
        language: str = 'en',
        custom_notes: str = '',
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        tool_key = tool_type if tool_type in WRITING_TOOL_TYPES else 'cover_letter'
        pi = (resume_data or {}).get('personal_info', {}) or {}
        name = pi.get('full_name') or 'Candidate'
        title = pi.get('title') or 'Software & Technology Professional'
        skills = ((resume_data or {}).get('skills') or {}).get('all', [])[:6]
        skills_str = ', '.join(skills) if skills else 'core technical and problem-solving skills'
        exp = ((resume_data or {}).get('experience') or [])
        top_exp = f"{exp[0].get('position', '')} at {exp[0].get('company', '')}".strip(' at') if exp else ''
        projs = ((resume_data or {}).get('projects') or [])
        top_proj = projs[0].get('name', '') if projs else ''

        def heuristic_generate() -> str:
            if language == 'hi':
                return (
                    f'आदरणीय {company_name} टीम,\n\n'
                    f'मैं {name} हूँ और {job_title} पद के लिए अपनी रुचि व्यक्त कर रहा/रही हूँ। '
                    f'मेरे पास {skills_str} का व्यावहारिक अनुभव है'
                    + (f' और मैंने {top_exp} में कार्य किया है' if top_exp else '')
                    + '।\n\nमैं अपने वास्तविक अनुभव और परियोजनाओं के साथ आपकी टीम में योगदान देने के लिए उत्सुक हूँ।\n\nधन्यवाद,\n'
                    + name
                )
            if language == 'hinglish':
                return (
                    f'Hi {company_name} Team,\n\n'
                    f'Main {name} hoon aur {job_title} role ke liye apply kar raha/rahi hoon. '
                    f'Mujhe {skills_str} mein hands-on experience hai'
                    + (f', aur maine {top_exp} mein kaam kiya hai' if top_exp else '')
                    + '.\n\nAgar aapko lagta hai ki meri profile match karti hai, toh interview schedule karne ke liye please batayein.\n\nBest regards,\n'
                    + name
                )

            if tool_key == 'linkedin_headline':
                return f'{title} | {skills_str} | Open to {job_title} Opportunities'
            if tool_key == 'resume_objective':
                return f'Motivated {title} seeking a {job_title} role at {company_name} to apply hands-on skills in {skills_str} and deliver reliable engineering outcomes.'
            if tool_key == 'professional_summary':
                return f'{title} with verified experience in {skills_str}. ' + (f'Previously {top_exp}. ' if top_exp else '') + f'Focused on building maintainable solutions and contributing effectively to {job_title} initiatives.'
            if tool_key in ('professional_bio', 'linkedin_bio'):
                return f"{name} is a {title} specializing in {skills_str}. " + (f"Notable project work includes {top_proj}. " if top_proj else '') + 'Always keen on clean architecture, continuous learning, and high-impact engineering collaboration.'
            if tool_key == 'github_readme':
                return f"# Hi, I'm {name}\n\n**{title}**\n\n### Core Stack\n{', '.join(f'`{s}`' for s in skills) if skills else '`Python` `JavaScript`'}\n\n" + (f"### Highlighted Project\n- **{top_proj}**\n" if top_proj else '') + '\n### Connect\n- Reach out for collaboration or engineering roles.'
            if tool_key == 'follow_up_email':
                return f'Subject: Following up on my {job_title} application — {name}\n\nDear {company_name},\n\nI hope you are doing well. I recently applied for the {job_title} position and wanted to kindly follow up on the status of my application. My background in {skills_str} aligns closely with the role.\n\nThank you for your time and consideration.\n\nBest regards,\n{name}'
            if tool_key == 'thank_you_email':
                return f'Subject: Thank you for the {job_title} conversation — {name}\n\nDear {company_name},\n\nThank you for taking the time to speak with me regarding the {job_title} role. I appreciated learning more about your engineering goals and remain enthusiastic about contributing with my experience in {skills_str}.\n\nWarm regards,\n{name}'
            if tool_key == 'recruiter_outreach' or tool_key == 'linkedin_message':
                return f'Hi {company_name} team — I am {name}, a {title} with experience in {skills_str}. I noticed your {job_title} opening and would welcome a brief chat if my verified background aligns with what your team needs.'
            if tool_key == 'internship_application_email':
                return f'Subject: Application for {job_title} Internship — {name}\n\nDear Hiring Team at {company_name},\n\nI am writing to apply for the {job_title} internship. I have built practical projects using {skills_str}' + (f' including {top_proj}' if top_proj else '') + ', and would be thrilled to learn and contribute with your team.\n\nBest regards,\n' + name
            if tool_key == 'recommendation_request':
                return f'Subject: Quick request for a professional recommendation — {name}\n\nHi,\n\nI hope all is well. I am applying for {job_title} opportunities and would be grateful if you could write a brief recommendation highlighting our collaboration' + (f' at {top_exp}' if top_exp else '') + '. Happy to share my current resume for context.\n\nThank you,\n' + name
            if tool_key == 'resignation_letter':
                return f'Dear Manager,\n\nPlease accept this letter as formal notice of my resignation from my position, effective after my standard notice period. Thank you for the opportunities and collaboration during my time with {company_name}. I will ensure a smooth handover of all ongoing work.\n\nSincerely,\n{name}'
            if tool_key == 'salary_negotiation':
                return f'Dear {company_name} Hiring Team,\n\nThank you very much for extending the offer for {job_title}. I am genuinely excited about joining the team. Based on my verified skills in {skills_str} and current market benchmarks for this role, I wanted to discuss whether there is flexibility in the base compensation component.\n\nThank you for your consideration,\n{name}'

            # Default Cover Letter
            tone_open = 'I am excited to apply' if tone == 'friendly' else 'I am writing to express my strong interest'
            return (
                f'Dear {company_name},\n\n'
                f'{tone_open} in the {job_title} position. As a {title} with practical experience in {skills_str}, '
                + (f'including my work as {top_exp}, ' if top_exp else '')
                + 'I focus on writing reliable software and collaborating effectively across product and engineering teams.\n\n'
                + (f'One example of my hands-on work is {top_proj}, where I applied these technologies to solve real technical challenges.\n\n' if top_proj else '')
                + f'Thank you for reviewing my application. I look forward to the opportunity to discuss how my background fits {company_name}.\n\nSincerely,\n{name}'
            )

        wrapped_jd, _ = AIOrchestrator.sanitize_for_prompt('job_description', job_description, max_len=2000)
        prompt = (
            f'Draft a {WRITING_TOOL_TYPES[tool_key]} for candidate "{name}" ({title}). '
            f'Target role: {job_title} at {company_name}. Tone: {tone}. Language: {language}. '
            f'Confirmed skills: {skills_str}. Confirmed experience: {top_exp}. '
            f'Custom notes: {custom_notes[:400]}. '
            f'NEVER invent metrics, degrees, or employers.\n{wrapped_jd}'
        )
        content = AIOrchestrator.run_text_completion(
            agent_name=f'writing_{tool_key}',
            prompt=prompt,
            fallback_fn=heuristic_generate,
            expect_json=False,
            user_id=user_id,
        )
        return {
            'tool_type': tool_key,
            'tool_label': WRITING_TOOL_TYPES[tool_key],
            'tone': tone,
            'language': language,
            'content': content,
        }
