import io
import os
from xml.sax.saxutils import escape as xml_escape
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PALETTES = {
    'minimal': {
        'primary': colors.HexColor('#1E293B'),
        'secondary': colors.HexColor('#475569'),
        'accent': colors.HexColor('#0F172A'),
        'line': colors.HexColor('#CBD5E1'),
        'bg_subtle': colors.HexColor('#F8FAFC'),
    },
    'modern': {
        'primary': colors.HexColor('#4338CA'),
        'secondary': colors.HexColor('#475569'),
        'accent': colors.HexColor('#6366F1'),
        'line': colors.HexColor('#E2E8F0'),
        'bg_subtle': colors.HexColor('#EEF2FF'),
    },
    'professional': {
        'primary': colors.HexColor('#0F172A'),
        'secondary': colors.HexColor('#334155'),
        'accent': colors.HexColor('#2563EB'),
        'line': colors.HexColor('#94A3B8'),
        'bg_subtle': colors.HexColor('#F1F5F9'),
    },
    'student': {
        'primary': colors.HexColor('#0F766E'),
        'secondary': colors.HexColor('#475569'),
        'accent': colors.HexColor('#2563EB'),
        'line': colors.HexColor('#99F6E4'),
        'bg_subtle': colors.HexColor('#F0FDFA'),
    },
}


def _esc(val: Any) -> str:
    return xml_escape(str(val or ''), entities={"'": '&apos;', '"': '&quot;'})


class PDFService:
    """Generates ATS-selectable A4 PDFs, DOCX files, and analysis reports."""

    @classmethod
    def generate_resume_pdf(
        cls,
        data: Dict[str, Any],
        template: str = 'modern',
        section_order: List[str] | None = None,
        custom_sections: List[Dict[str, Any]] | None = None,
    ) -> io.BytesIO:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        palette = dict(PALETTES.get(template, PALETTES['modern']))
        style_cfg = data.get('style_settings', {}) or {}
        if style_cfg.get('accent_hex') and str(style_cfg['accent_hex']).startswith('#') and len(str(style_cfg['accent_hex'])) == 7:
            try:
                palette['accent'] = colors.HexColor(style_cfg['accent_hex'])
            except Exception:
                pass

        font_base = 'Times-Roman' if style_cfg.get('font') == 'serif' else 'Helvetica'
        font_bold = 'Times-Bold' if font_base == 'Times-Roman' else 'Helvetica-Bold'
        font_italic = 'Times-Italic' if font_base == 'Times-Roman' else 'Helvetica-Oblique'

        styles = getSampleStyleSheet()
        align_hdr = TA_CENTER if template == 'minimal' else TA_LEFT

        name_style = ParagraphStyle(
            'ResumeName', parent=styles['Normal'], fontName=font_bold, fontSize=21, leading=25,
            textColor=palette['primary'], alignment=align_hdr,
        )
        title_style = ParagraphStyle(
            'ResumeTitle', parent=styles['Normal'], fontName=font_bold, fontSize=11.5, leading=15,
            textColor=palette['accent'], alignment=align_hdr,
        )
        contact_style = ParagraphStyle(
            'ResumeContact', parent=styles['Normal'], fontName=font_base, fontSize=9, leading=13,
            textColor=palette['secondary'], alignment=align_hdr,
        )
        section_heading_style = ParagraphStyle(
            'SectionHeading', parent=styles['Normal'], fontName=font_bold, fontSize=11.5, leading=15,
            textColor=palette['primary'], spaceAfter=4, textTransform='uppercase',
        )
        item_title_style = ParagraphStyle(
            'ItemTitle', parent=styles['Normal'], fontName=font_bold, fontSize=10, leading=14,
            textColor=palette['primary'],
        )
        item_sub_style = ParagraphStyle(
            'ItemSub', parent=styles['Normal'], fontName=font_base, fontSize=9, leading=13,
            textColor=palette['secondary'],
        )
        body_style = ParagraphStyle(
            'Body', parent=styles['Normal'], fontName=font_base, fontSize=9.5, leading=13.5,
            textColor=colors.HexColor('#1E293B'),
        )
        bullet_style = ParagraphStyle(
            'Bullet', parent=styles['Normal'], fontName=font_base, fontSize=9, leading=13,
            leftIndent=12, textColor=colors.HexColor('#1E293B'),
        )

        story = []
        info = data.get('personal_info', {}) or {}
        full_name = _esc(info.get('full_name') or 'Your Name')
        title = _esc(info.get('title') or '')

        story.append(Paragraph(full_name, name_style))
        if title:
            story.append(Paragraph(title, title_style))
            story.append(Spacer(1, 3))

        contact_parts = [_esc(info[k]) for k in ['email', 'phone', 'location', 'linkedin', 'github', 'portfolio'] if info.get(k)]
        if contact_parts:
            story.append(Paragraph(' • '.join(contact_parts), contact_style))

        story.append(Spacer(1, 8))
        story.append(HRFlowable(width='100%', thickness=1.5, color=palette['line'], spaceBefore=1, spaceAfter=8))

        default_order = ['summary', 'education', 'skills', 'experience', 'projects', 'certifications', 'achievements'] if template == 'student' else ['summary', 'skills', 'experience', 'projects', 'education', 'certifications', 'achievements']
        order = section_order or data.get('section_order') or default_order

        def render_summary():
            summary = info.get('summary', '')
            if summary:
                story.append(Paragraph('Professional Summary', section_heading_style))
                story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
                story.append(Paragraph(_esc(summary), body_style))
                story.append(Spacer(1, 10))

        def render_skills():
            skills_dict = data.get('skills', {})
            all_skills = skills_dict.get('all', []) if isinstance(skills_dict, dict) else skills_dict
            if not all_skills:
                return
            story.append(Paragraph('Skills & Technologies', section_heading_style))
            story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
            if isinstance(skills_dict, dict) and any(skills_dict.get(cat) for cat in ['programming_languages', 'frameworks', 'databases', 'tools', 'cloud']):
                labels = {
                    'programming_languages': 'Languages',
                    'frameworks': 'Frameworks & Libraries',
                    'databases': 'Databases',
                    'cloud': 'Cloud & DevOps',
                    'tools': 'Tools',
                    'soft_skills': 'Soft Skills',
                }
                for cat_key, cat_label in labels.items():
                    sub_list = skills_dict.get(cat_key, [])
                    if sub_list:
                        escaped_list = ', '.join(_esc(s) for s in sub_list)
                        story.append(Paragraph(f'<b>{_esc(cat_label)}:</b> {escaped_list}', body_style))
                        story.append(Spacer(1, 2))
            else:
                skills_str = ', '.join(_esc(s) for s in all_skills) if isinstance(all_skills, list) else _esc(all_skills)
                story.append(Paragraph(skills_str, body_style))
            story.append(Spacer(1, 10))

        def render_experience():
            experience = data.get('experience', []) or []
            if not experience:
                return
            story.append(Paragraph('Experience', section_heading_style))
            story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
            for exp in experience:
                role = _esc(exp.get('position') or 'Position')
                company = _esc(exp.get('company') or 'Company')
                dates = _esc(f"{exp.get('start_date', '')} – {exp.get('end_date', 'Present')}".strip(' –'))
                loc = _esc(exp.get('location') or '')
                header_left = f'<b>{role}</b> — {company}'
                header_right = f'{dates}' + (f' | {loc}' if loc else '')
                tbl = Table(
                    [[Paragraph(header_left, item_title_style), Paragraph(header_right, ParagraphStyle('RightDates', parent=item_sub_style, alignment=TA_RIGHT))]],
                    colWidths=[380, 140],
                )
                tbl.setStyle(TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('LEFTPADDING', (0, 0), (-1, -1), 0),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                    ('TOPPADDING', (0, 0), (-1, -1), 0),
                ]))
                story.append(tbl)
                desc = exp.get('description', '')
                if desc:
                    for l in [x.strip() for x in desc.split('\n') if x.strip()]:
                        story.append(Paragraph(f'• {_esc(l.lstrip("•-* "))}', bullet_style))
                story.append(Spacer(1, 6))
            story.append(Spacer(1, 4))

        def render_projects():
            projects = data.get('projects', []) or []
            if not projects:
                return
            story.append(Paragraph('Key Projects', section_heading_style))
            story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
            for proj in projects:
                name = _esc(proj.get('name') or 'Project')
                tech = _esc(proj.get('technologies') or '')
                gh = proj.get('github') or ''
                demo = proj.get('live_demo') or ''
                title_part = f'<b>{name}</b>' + (f' | <i>{tech}</i>' if tech else '')
                links_part = []
                if gh:
                    href = gh if gh.startswith('http') else f'https://{gh}'
                    links_part.append(f"<a href='{_esc(href)}' color='blue'>GitHub</a>")
                if demo:
                    href = demo if demo.startswith('http') else f'https://{demo}'
                    links_part.append(f"<a href='{_esc(href)}' color='blue'>Live Demo</a>")
                tbl = Table(
                    [[Paragraph(title_part, item_title_style), Paragraph(' | '.join(links_part), ParagraphStyle('RightLinks', parent=item_sub_style, alignment=TA_RIGHT))]],
                    colWidths=[400, 120],
                )
                tbl.setStyle(TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('LEFTPADDING', (0, 0), (-1, -1), 0),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                ]))
                story.append(tbl)
                desc = proj.get('description', '')
                if desc:
                    for l in [x.strip() for x in desc.split('\n') if x.strip()]:
                        story.append(Paragraph(f'• {_esc(l.lstrip("•-* "))}', bullet_style))
                story.append(Spacer(1, 6))
            story.append(Spacer(1, 4))

        def render_education():
            education = data.get('education', []) or []
            if not education:
                return
            story.append(Paragraph('Education', section_heading_style))
            story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
            for edu in education:
                deg = _esc(edu.get('degree') or 'Degree')
                inst = _esc(edu.get('institution') or 'Institution')
                field = _esc(edu.get('field') or '')
                dates = _esc(f"{edu.get('start_date', '')} – {edu.get('end_date', '')}".strip(' –'))
                gpa = _esc(edu.get('cgpa') or edu.get('percentage') or '')
                deg_str = f'<b>{deg}</b>' + (f' in {field}' if field else '') + f' — {inst}'
                meta_str = f'{dates}' + (f' | Score: {gpa}' if gpa else '')
                tbl = Table(
                    [[Paragraph(deg_str, item_title_style), Paragraph(meta_str, ParagraphStyle('RightEdu', parent=item_sub_style, alignment=TA_RIGHT))]],
                    colWidths=[380, 140],
                )
                tbl.setStyle(TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('LEFTPADDING', (0, 0), (-1, -1), 0),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                ]))
                story.append(tbl)
                coursework = edu.get('relevant_coursework', '')
                if coursework:
                    story.append(Paragraph(f'<b>Relevant Coursework:</b> {_esc(coursework)}', body_style))
                story.append(Spacer(1, 5))
            story.append(Spacer(1, 4))

        rendered_cert_ach = False

        def render_certs_and_ach():
            nonlocal rendered_cert_ach
            if rendered_cert_ach:
                return
            certs = data.get('certifications', []) or []
            achieves = data.get('achievements', []) or []
            if not certs and not achieves:
                return
            rendered_cert_ach = True
            story.append(Paragraph('Certifications & Achievements', section_heading_style))
            story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
            for c in certs:
                cert_title = _esc(c.get('certification') or c.get('name', ''))
                issuer = _esc(c.get('issuer', ''))
                date = _esc(c.get('date', ''))
                line = f'• <b>{cert_title}</b>' + (f' — {issuer}' if issuer else '') + (f' ({date})' if date else '')
                story.append(Paragraph(line, bullet_style))
            for a in achieves:
                title_a = _esc(a.get('title', ''))
                desc_a = _esc(a.get('description', ''))
                line = f'• <b>{title_a}</b>' + (f': {desc_a}' if desc_a else '')
                story.append(Paragraph(line, bullet_style))

        section_map = {
            'summary': render_summary,
            'skills': render_skills,
            'experience': render_experience,
            'projects': render_projects,
            'education': render_education,
            'certifications': render_certs_and_ach,
            'achievements': render_certs_and_ach,
        }
        for sec in order:
            fn = section_map.get(sec)
            if fn:
                fn()

        for custom in (custom_sections or data.get('custom_sections') or []):
            ctitle = _esc(custom.get('title', 'Additional Information'))
            ccontent = custom.get('content', '')
            if ccontent:
                story.append(Paragraph(ctitle, section_heading_style))
                story.append(HRFlowable(width='100%', thickness=0.75, color=palette['accent'], spaceBefore=1, spaceAfter=4))
                for l in [x.strip() for x in str(ccontent).split('\n') if x.strip()]:
                    story.append(Paragraph(f'• {_esc(l.lstrip("•-* "))}', bullet_style))
                story.append(Spacer(1, 6))

        doc.build(story)
        buffer.seek(0)
        return buffer

    @classmethod
    def generate_resume_docx(cls, data: Dict[str, Any]) -> io.BytesIO:
        """Generate a clean ATS-friendly DOCX resume using python-docx."""
        import docx
        from docx.shared import Pt

        document = docx.Document()
        style = document.styles['Normal']
        style.font.name = 'Calibri'
        style.font.size = Pt(10.5)

        info = data.get('personal_info', {}) or {}
        heading = document.add_heading(info.get('full_name') or 'Your Name', level=0)
        if info.get('title'):
            p = document.add_paragraph(info['title'])
            p.runs[0].bold = True

        contacts = [info[k] for k in ['email', 'phone', 'location', 'linkedin', 'github', 'portfolio'] if info.get(k)]
        if contacts:
            document.add_paragraph(' | '.join(contacts))

        if info.get('summary'):
            document.add_heading('Professional Summary', level=1)
            document.add_paragraph(info['summary'])

        skills = data.get('skills', {})
        all_skills = skills.get('all', []) if isinstance(skills, dict) else skills
        if all_skills:
            document.add_heading('Skills', level=1)
            document.add_paragraph(', '.join(all_skills) if isinstance(all_skills, list) else str(all_skills))

        if data.get('experience'):
            document.add_heading('Experience', level=1)
            for exp in data['experience']:
                p = document.add_paragraph()
                r = p.add_run(f"{exp.get('position', '')} — {exp.get('company', '')} ({exp.get('start_date', '')} – {exp.get('end_date', 'Present')})")
                r.bold = True
                for l in [x.strip() for x in (exp.get('description') or '').split('\n') if x.strip()]:
                    document.add_paragraph(l.lstrip('•-* '), style='List Bullet')

        if data.get('projects'):
            document.add_heading('Projects', level=1)
            for proj in data['projects']:
                p = document.add_paragraph()
                r = p.add_run(f"{proj.get('name', '')}" + (f" | {proj.get('technologies', '')}" if proj.get('technologies') else ''))
                r.bold = True
                for l in [x.strip() for x in (proj.get('description') or '').split('\n') if x.strip()]:
                    document.add_paragraph(l.lstrip('•-* '), style='List Bullet')

        if data.get('education'):
            document.add_heading('Education', level=1)
            for edu in data['education']:
                document.add_paragraph(
                    f"{edu.get('degree', '')} — {edu.get('institution', '')} ({edu.get('start_date', '')} – {edu.get('end_date', '')})"
                    + (f" | GPA/Score: {edu.get('cgpa') or edu.get('percentage')}" if (edu.get('cgpa') or edu.get('percentage')) else '')
                )

        if data.get('certifications') or data.get('achievements'):
            document.add_heading('Certifications & Achievements', level=1)
            for c in data.get('certifications', []):
                document.add_paragraph(f"{c.get('certification') or c.get('name', '')} {c.get('issuer', '')}".strip(), style='List Bullet')
            for a in data.get('achievements', []):
                document.add_paragraph(f"{a.get('title', '')}: {a.get('description', '')}".strip(': '), style='List Bullet')

        buf = io.BytesIO()
        document.save(buf)
        buf.seek(0)
        return buf

    @classmethod
    def generate_analysis_report_pdf(cls, analysis_data: Dict[str, Any], resume_data: Dict[str, Any]) -> io.BytesIO:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36
        )

        styles = getSampleStyleSheet()
        palette = PALETTES['professional']

        title_style = ParagraphStyle(
            'ReportTitle', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=22, leading=26,
            textColor=palette['primary'], alignment=TA_CENTER,
        )
        subtitle_style = ParagraphStyle(
            'ReportSubtitle', parent=styles['Normal'], fontName='Helvetica', fontSize=11, leading=15,
            textColor=palette['secondary'], alignment=TA_CENTER,
        )
        heading_style = ParagraphStyle(
            'SectionHead', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=13, leading=16,
            textColor=palette['primary'], spaceBefore=12, spaceAfter=6,
        )
        body_style = ParagraphStyle(
            'ReportBody', parent=styles['Normal'], fontName='Helvetica', fontSize=9.5, leading=14,
            textColor=colors.HexColor('#1E293B'),
        )

        story = []
        logo_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static', 'images', 'careerlense-logo.png'))
        if os.path.exists(logo_path):
            try:
                logo_img = RLImage(logo_path, width=1.4 * inch, height=1.09 * inch)
                logo_img.hAlign = 'CENTER'
                story.append(logo_img)
                story.append(Spacer(1, 4))
            except Exception:
                pass

        story.append(Paragraph('CareerLense — Resume Quality & ATS Analysis Report', title_style))
        story.append(Spacer(1, 4))
        name = _esc(resume_data.get('personal_info', {}).get('full_name', 'Candidate'))
        story.append(Paragraph(f'Comprehensive Evaluation for <b>{name}</b> | Generated by CareerLense AI', subtitle_style))
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width='100%', thickness=1.5, color=palette['primary'], spaceBefore=2, spaceAfter=12))

        overall_score = int(analysis_data.get('overall_score', 82))
        ats_score = int(analysis_data.get('ats_style_score', 88))
        score_table = Table(
            [[
                Paragraph('<b>Estimated Resume Quality Score</b>', body_style),
                Paragraph(f"<b><font size=18 color='#2563EB'>{overall_score} / 100</font></b>", body_style),
                Paragraph('<b>ATS Readability Indicator</b>', body_style),
                Paragraph(f"<b><font size=18 color='#059669'>{ats_score}%</font></b>", body_style),
            ]],
            colWidths=[150, 110, 150, 110],
        )
        score_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F8FAFC')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#CBD5E1')),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(score_table)
        story.append(Spacer(1, 12))

        story.append(Paragraph('Score Breakdown by Section', heading_style))
        breakdown = analysis_data.get('section_scores', {})
        bd_data = [['Section', 'Score', 'Weight', 'Assessment']]
        labels = [
            ('Content Quality', 'content', '20%'),
            ('Technical Skills', 'skills', '15%'),
            ('Key Projects', 'projects', '15%'),
            ('Experience Trajectory', 'experience', '15%'),
            ('Academic Background', 'education', '10%'),
            ('Formatting & Structure', 'formatting', '10%'),
            ('Header Completeness', 'completeness', '15%'),
        ]
        for name_label, key, wt in labels:
            val = breakdown.get(key, 80)
            status = 'Strong' if val >= 80 else ('Needs Polish' if val >= 65 else 'Attention Required')
            bd_data.append([name_label, f'{val}/100', wt, status])

        bd_table = Table(bd_data, colWidths=[160, 90, 80, 190])
        bd_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0F172A')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ]))
        story.append(bd_table)
        story.append(Spacer(1, 12))

        story.append(Paragraph('Identified Strengths', heading_style))
        for s in (analysis_data.get('strengths') or [])[:4]:
            story.append(Paragraph(f'✓ <b>{_esc(s)}</b>', body_style))
            story.append(Spacer(1, 3))

        story.append(Spacer(1, 6))
        story.append(Paragraph('Areas Needing Attention', heading_style))
        for w in (analysis_data.get('weaknesses') or [])[:4]:
            story.append(Paragraph(f'⚠ <b>{_esc(w)}</b>', body_style))
            story.append(Spacer(1, 3))

        missing = analysis_data.get('missing_items') or []
        if missing:
            story.append(Spacer(1, 6))
            story.append(Paragraph('Missing Items', heading_style))
            for m in missing[:4]:
                story.append(Paragraph(f'✕ <b>{_esc(m)}</b>', body_style))
                story.append(Spacer(1, 3))

        story.append(Spacer(1, 6))
        story.append(Paragraph('AI Recommendations & Action Plan', heading_style))
        for i, sug in enumerate((analysis_data.get('suggestions') or [])[:4], 1):
            sec = _esc(sug.get('section', 'General'))
            prob = _esc(sug.get('problem') or sug.get('issue', ''))
            rec = _esc(sug.get('recommendation') or sug.get('suggestion', ''))
            ex = _esc(sug.get('example_improvement', ''))
            story.append(Paragraph(f'<b>{i}. [{sec}] {prob}</b>', body_style))
            story.append(Paragraph(f'<i>Recommendation:</i> {rec}', body_style))
            if ex:
                story.append(Paragraph(f"<i>Example:</i> <font color='#475569'>{ex}</font>", body_style))
            story.append(Spacer(1, 6))

        story.append(Spacer(1, 10))
        story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#94A3B8'), spaceBefore=4, spaceAfter=6))
        story.append(Paragraph(
            '<b>Disclaimer:</b> CareerLense scores and suggestions are analytical estimates meant for self-improvement and readability optimization. They do not constitute a guarantee of employment, hiring outcomes, or specific ATS algorithm pass rates.',
            ParagraphStyle('Disclaimer', parent=styles['Normal'], fontSize=8, leading=10, textColor=colors.HexColor('#64748B')),
        ))

        doc.build(story)
        buffer.seek(0)
        return buffer
