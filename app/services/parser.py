import os
import re
from typing import Any, Dict, List, Optional

from ..utils.helpers import clean_text
from ..utils.security import validate_file_magic

SKILL_TAXONOMY = {
    'programming_languages': [
        'python', 'javascript', 'typescript', 'java', 'c++', 'c#', 'c', 'go', 'golang',
        'rust', 'php', 'ruby', 'swift', 'kotlin', 'dart', 'scala', 'r', 'matlab', 'perl', 'shell', 'bash'
    ],
    'frameworks': [
        'react', 'react.js', 'reactjs', 'vue', 'vue.js', 'angular', 'next.js', 'nextjs', 'nuxt.js',
        'flask', 'django', 'fastapi', 'spring boot', 'express', 'express.js', 'node.js', 'nodejs',
        'laravel', 'asp.net', 'ruby on rails', 'flutter', 'react native', 'tailwind css', 'bootstrap',
        'jquery', 'redux', 'graphql', 'pytorch', 'tensorflow', 'scikit-learn', 'langchain'
    ],
    'databases': [
        'sql', 'mysql', 'postgresql', 'postgres', 'sqlite', 'mongodb', 'redis', 'cassandra',
        'dynamodb', 'mariadb', 'oracle', 'firebase', 'firestore', 'supabase', 'elasticsearch', 'pgvector'
    ],
    'cloud': [
        'aws', 'amazon web services', 'azure', 'google cloud', 'gcp', 'docker', 'kubernetes',
        'terraform', 'ci/cd', 'github actions', 'jenkins', 'gitlab ci', 'heroku', 'vercel', 'netlify', 'render'
    ],
    'tools': [
        'git', 'github', 'gitlab', 'bitbucket', 'jira', 'confluence', 'figma', 'postman',
        'linux', 'vim', 'vs code', 'npm', 'webpack', 'vite', 'pycharm', 'pytest', 'playwright'
    ],
    'soft_skills': [
        'leadership', 'teamwork', 'communication', 'problem solving', 'critical thinking',
        'adaptability', 'collaboration', 'time management', 'project management', 'agile', 'scrum', 'mentoring'
    ]
}

SPOKEN_LANGUAGES = [
    'english', 'hindi', 'spanish', 'french', 'german', 'mandarin', 'japanese',
    'bengali', 'tamil', 'telugu', 'marathi', 'kannada', 'gujarati', 'punjabi', 'urdu'
]


def _ocr_image_bytes(image_bytes: bytes, mime_type: str = 'image/png') -> str:
    """
    Attempt OCR only when text layer is unavailable.
    1) Try local pytesseract + tesseract binary if installed.
    2) Try configured Vision LLM (Gemini) if key is available.
    """
    try:
        import io
        import pytesseract  # type: ignore
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes))
        txt = pytesseract.image_to_string(img)
        if txt and txt.strip():
            return clean_text(txt)
    except Exception:
        pass

    try:
        from ..config import Config
        gemini_key = str(Config.get_runtime('GEMINI_API_KEY', '')).strip()
        if gemini_key:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            resp = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[
                    'Extract all visible resume text verbatim without adding or inventing anything.',
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                ],
            )
            if resp.text and resp.text.strip():
                return clean_text(resp.text)
    except Exception:
        pass

    return ''


def extract_text_from_pdf(filepath: str) -> str:
    """Extract text from PDF using PyMuPDF, pypdf fallback, and OCR only if needed."""
    text = ''
    is_encrypted = False

    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(filepath)
        if doc.is_encrypted:
            is_encrypted = True
            doc.close()
            raise ValueError('The uploaded PDF is password-protected or encrypted. Please upload an unlocked PDF.')
        for page in doc:
            page_text = page.get_text()
            if page_text:
                text += page_text + '\n'
        if not text.strip() and len(doc) > 0:
            # No usable text layer: try OCR on first 3 pages
            ocr_parts = []
            for idx in range(min(3, len(doc))):
                pix = doc[idx].get_pixmap(dpi=180)
                ocr_txt = _ocr_image_bytes(pix.tobytes('png'), mime_type='image/png')
                if ocr_txt:
                    ocr_parts.append(ocr_txt)
            if ocr_parts:
                text = '\n'.join(ocr_parts)
        doc.close()
        if text.strip():
            return clean_text(text)
    except ValueError:
        raise
    except Exception:
        pass

    if not is_encrypted:
        try:
            from pypdf import PdfReader
            reader = PdfReader(filepath)
            if reader.is_encrypted:
                raise ValueError('The uploaded PDF is encrypted. Please remove password protection first.')
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + '\n'
            if text.strip():
                return clean_text(text)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f'Failed to extract text from PDF: {str(e)}')

    raise ValueError('The uploaded PDF appears to be empty or contains scanned images without an active OCR engine.')


def extract_text_from_docx(filepath: str) -> str:
    """Extract text from DOCX using python-docx."""
    try:
        import docx
        doc = docx.Document(filepath)
        full_text = []
        for para in doc.paragraphs:
            if para.text:
                full_text.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    full_text.append(' | '.join(row_text))
        extracted = '\n'.join(full_text)
        if not extracted.strip():
            raise ValueError('The DOCX file is empty.')
        return clean_text(extracted)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'Failed to read DOCX file: {str(e)}')


def extract_text_from_txt(filepath: str) -> str:
    try:
        with open(filepath, 'rb') as f:
            raw = f.read()
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
        cleaned = clean_text(text)
        if not cleaned:
            raise ValueError('The uploaded TXT file is empty.')
        return cleaned
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'Failed to read TXT file: {str(e)}')


def extract_text_from_image(filepath: str, ext: str) -> str:
    try:
        with open(filepath, 'rb') as f:
            raw = f.read()
        mime = 'image/png' if ext == 'png' else 'image/jpeg'
        extracted = _ocr_image_bytes(raw, mime_type=mime)
        if not extracted.strip():
            raise ValueError(
                'Could not extract readable text from this image. Upload a text-based PDF/DOCX/TXT, or configure Tesseract/Gemini OCR.'
            )
        return extracted
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'Failed to process image file: {str(e)}')


class ResumeParser:
    """Multi-format resume parser returning structured JSON + field confidence scores."""

    @classmethod
    def parse_file(cls, filepath: str) -> Dict[str, Any]:
        ext = filepath.rsplit('.', 1)[-1].lower()
        ok, err = validate_file_magic(filepath, ext)
        if not ok:
            raise ValueError(err)

        ocr_used = False
        if ext == 'pdf':
            raw_text = extract_text_from_pdf(filepath)
        elif ext == 'docx':
            raw_text = extract_text_from_docx(filepath)
        elif ext == 'txt':
            raw_text = extract_text_from_txt(filepath)
        elif ext in ('png', 'jpg', 'jpeg'):
            raw_text = extract_text_from_image(filepath, ext)
            ocr_used = True
        else:
            raise ValueError(f'Unsupported file format: .{ext}')

        structured = cls.parse_text(raw_text)
        structured['parser_meta'] = {
            'source_format': ext,
            'ocr_used': ocr_used,
            'confidence': structured.pop('_confidence', {}),
            'uncertain_fields': structured.pop('_uncertain_fields', []),
        }
        return {
            'raw_text': raw_text,
            'structured_data': structured,
        }

    @classmethod
    def parse_text(cls, text: str) -> Dict[str, Any]:
        text = clean_text(text)
        lines = [line.strip() for line in text.split('\n') if line.strip()]

        contact_info = cls.extract_contact_info(text, lines)
        sections = cls.split_sections(text)

        skills = cls.extract_skills(text)
        education = cls.extract_education(sections.get('education', ''))
        experience = cls.extract_experience(sections.get('experience', ''))
        projects = cls.extract_projects(sections.get('projects', ''))
        certifications = cls.extract_certifications(sections.get('certifications', ''))
        achievements = cls.extract_achievements(sections.get('achievements', ''))
        languages = cls.extract_spoken_languages(sections.get('languages', '') or text)
        summary = sections.get('summary', '') or contact_info.get('summary', '')

        personal_info = {
            'full_name': contact_info.get('full_name', ''),
            'title': contact_info.get('title', ''),
            'email': contact_info.get('email', ''),
            'phone': contact_info.get('phone', ''),
            'location': contact_info.get('location', ''),
            'linkedin': contact_info.get('linkedin', ''),
            'github': contact_info.get('github', ''),
            'portfolio': contact_info.get('portfolio', ''),
            'other_links': contact_info.get('other_links', []),
            'summary': summary,
        }

        confidence = cls._compute_confidence(
            personal_info, education, skills, experience, projects, sections
        )
        uncertain_fields = [k for k, v in confidence.items() if v < 0.65]

        return {
            'personal_info': personal_info,
            'education': education,
            'skills': skills,
            'experience': experience,
            'projects': projects,
            'certifications': certifications,
            'achievements': achievements,
            'languages': languages,
            'detected_sections': list(sections.keys()),
            '_confidence': confidence,
            '_uncertain_fields': uncertain_fields,
        }

    @classmethod
    def _compute_confidence(
        cls,
        personal_info: Dict[str, Any],
        education: List[Dict[str, Any]],
        skills: Dict[str, Any],
        experience: List[Dict[str, Any]],
        projects: List[Dict[str, Any]],
        sections: Dict[str, str],
    ) -> Dict[str, float]:
        conf: Dict[str, float] = {
            'full_name': 0.92 if len(personal_info.get('full_name', '').split()) >= 2 else (0.5 if personal_info.get('full_name') else 0.0),
            'title': 0.78 if personal_info.get('title') else 0.3,
            'email': 0.98 if personal_info.get('email') else 0.0,
            'phone': 0.90 if personal_info.get('phone') else 0.0,
            'location': 0.75 if personal_info.get('location') else 0.25,
            'linkedin': 0.95 if personal_info.get('linkedin') else 0.0,
            'github': 0.95 if personal_info.get('github') else 0.0,
            'summary': 0.85 if 'summary' in sections and len(personal_info.get('summary', '').split()) >= 10 else (0.5 if personal_info.get('summary') else 0.0),
            'skills': 0.92 if len(skills.get('all', [])) >= 4 else (0.6 if skills.get('all') else 0.2),
            'education': 0.90 if education and any(e.get('degree') for e in education) else (0.6 if education else 0.0),
            'experience': 0.85 if experience and any(e.get('start_date') for e in experience) else (0.55 if experience else 0.0),
            'projects': 0.85 if projects else 0.0,
        }
        return conf

    @classmethod
    def extract_contact_info(cls, text: str, lines: List[str]) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            'full_name': '',
            'title': '',
            'email': '',
            'phone': '',
            'location': '',
            'linkedin': '',
            'github': '',
            'portfolio': '',
            'other_links': [],
            'summary': ''
        }

        email_match = re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b', text)
        if email_match:
            info['email'] = email_match.group(0)

        phone_match = re.search(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\+91[-.\s]?\d{10}', text)
        if phone_match:
            info['phone'] = phone_match.group(0).strip()

        linkedin_match = re.search(r'(https?://)?(www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?', text, re.IGNORECASE)
        if linkedin_match:
            info['linkedin'] = linkedin_match.group(0).strip()

        github_match = re.search(r'(https?://)?(www\.)?github\.com/[A-Za-z0-9_-]+/?', text, re.IGNORECASE)
        if github_match:
            info['github'] = github_match.group(0).strip()

        all_urls = re.findall(r'(?:https?://)?(?:www\.)?[a-zA-Z0-9-]+\.(?:io|me|dev|app|tech|org|net|com|xyz|in)(?:/[a-zA-Z0-9_./-]+)?', text, re.IGNORECASE)
        other_links = []
        for u in all_urls:
            ul = u.lower()
            if 'linkedin.com' in ul or 'github.com' in ul or '@' in u:
                continue
            if not info['portfolio']:
                info['portfolio'] = u
            elif u not in other_links and u != info['portfolio']:
                other_links.append(u)
        info['other_links'] = other_links[:5]

        for line in lines[:5]:
            clean_line = line.strip()
            if '@' in clean_line or 'http' in clean_line or 'linkedin' in clean_line.lower() or 'github' in clean_line.lower():
                continue
            if len(clean_line.split()) in [2, 3, 4] and re.match(r'^[A-Z][a-zA-Z\.\s\'-]+$', clean_line):
                if clean_line.upper() not in ['RESUME', 'CURRICULUM VITAE', 'CV', 'PROFILE', 'EXPERIENCE', 'EDUCATION']:
                    info['full_name'] = clean_line
                    break

        if info['full_name']:
            try:
                name_idx = lines.index(info['full_name'])
                if name_idx + 1 < len(lines):
                    candidate_title = lines[name_idx + 1]
                    if len(candidate_title.split()) <= 6 and '@' not in candidate_title and not re.search(r'\d', candidate_title):
                        info['title'] = candidate_title
            except Exception:
                pass

        loc_match = re.search(r'\b([A-Z][a-zA-Z]+(?:[\s-][A-Z][a-zA-Z]+)?),\s*([A-Z]{2}|[A-Z][a-zA-Z]+)\b', text)
        if loc_match:
            info['location'] = loc_match.group(0)

        return info

    @classmethod
    def split_sections(cls, text: str) -> Dict[str, str]:
        section_patterns = {
            'summary': r'(?:professional\s+summary|summary|profile|about\s+me|career\s+objective|objective)',
            'education': r'(?:education|academic\s+background|qualifications|academics)',
            'experience': r'(?:experience|work\s+experience|employment\s+history|professional\s+experience|internships)',
            'projects': r'(?:projects|personal\s+projects|academic\s+projects|key\s+projects)',
            'skills': r'(?:skills|technical\s+skills|core\s+competencies|technologies|expertise)',
            'certifications': r'(?:certifications|certificates|licenses|courses)',
            'achievements': r'(?:achievements|awards|honors|extracurricular|publications)',
            'languages': r'(?:languages|spoken\s+languages)'
        }

        combined_pattern = r'(?im)^(?:\s*[\#\*\-]?\s*)(?P<sec>' + '|'.join(section_patterns.values()) + r')(?:\s*[:\-]|\s*$)'
        matches = list(re.finditer(combined_pattern, text))
        sections = {}

        if not matches:
            return cls._fallback_section_split(text, section_patterns)

        for i, match in enumerate(matches):
            header_text = match.group('sec').lower()
            sec_name = None
            for key, pat in section_patterns.items():
                if re.match(pat, header_text, re.IGNORECASE):
                    sec_name = key
                    break
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sec_content = text[start:end].strip()
            if sec_name:
                sections[sec_name] = sec_content

        return sections

    @classmethod
    def _fallback_section_split(cls, text: str, patterns: Dict[str, str]) -> Dict[str, str]:
        lines = text.split('\n')
        current_sec = None
        sections: Dict[str, List[str]] = {}
        for line in lines:
            line_str = line.strip()
            found = False
            for sec, pat in patterns.items():
                if re.match(rf'^{pat}[:\s]*$', line_str, re.IGNORECASE):
                    current_sec = sec
                    sections[current_sec] = []
                    found = True
                    break
            if not found and current_sec:
                sections[current_sec].append(line_str)
        return {k: '\n'.join(v).strip() for k, v in sections.items()}

    @classmethod
    def extract_skills(cls, text: str) -> Dict[str, List[str]]:
        text_lower = text.lower()
        extracted: Dict[str, List[str]] = {
            'programming_languages': [],
            'frameworks': [],
            'databases': [],
            'cloud': [],
            'tools': [],
            'soft_skills': [],
            'all': []
        }
        found_set = set()
        custom_names = {
            'javascript': 'JavaScript', 'typescript': 'TypeScript', 'python': 'Python',
            'c++': 'C++', 'c#': 'C#', 'php': 'PHP', 'postgresql': 'PostgreSQL',
            'mysql': 'MySQL', 'mongodb': 'MongoDB', 'sqlite': 'SQLite', 'react': 'React',
            'react.js': 'React', 'reactjs': 'React', 'vue': 'Vue.js', 'vue.js': 'Vue.js',
            'node.js': 'Node.js', 'nodejs': 'Node.js', 'express': 'Express.js',
            'next.js': 'Next.js', 'aws': 'AWS', 'gcp': 'Google Cloud (GCP)', 'docker': 'Docker',
            'kubernetes': 'Kubernetes', 'ci/cd': 'CI/CD', 'git': 'Git', 'github': 'GitHub',
            'tailwind css': 'Tailwind CSS', 'graphql': 'GraphQL', 'rest apis': 'REST APIs',
            'pytorch': 'PyTorch', 'tensorflow': 'TensorFlow', 'scikit-learn': 'Scikit-learn',
            'pgvector': 'pgvector', 'pytest': 'pytest', 'playwright': 'Playwright',
        }

        for category, skills_list in SKILL_TAXONOMY.items():
            for skill in skills_list:
                escaped = re.escape(skill)
                if escaped.endswith(r'\+') or escaped.endswith(r'\#'):
                    pattern = rf'(?:^|[\s,;/|•\(\)])({escaped})(?:$|[\s,;/|•\(\)])'
                else:
                    pattern = rf'\b{escaped}\b'
                if re.search(pattern, text_lower):
                    display_name = skill.title() if len(skill) > 3 and not skill.isupper() else skill.upper()
                    formatted = custom_names.get(skill.lower(), display_name)
                    if formatted not in extracted[category]:
                        extracted[category].append(formatted)
                    if formatted not in found_set:
                        found_set.add(formatted)
                        extracted['all'].append(formatted)
        return extracted

    @classmethod
    def extract_spoken_languages(cls, text: str) -> List[str]:
        tl = (text or '').lower()
        return [lang.capitalize() for lang in SPOKEN_LANGUAGES if re.search(rf'\b{re.escape(lang)}\b', tl)]

    @classmethod
    def extract_education(cls, text: str) -> List[Dict[str, Any]]:
        entries = []
        if not text:
            return entries
        degree_keywords = [
            'Bachelor', 'B.Tech', 'B.E.', 'BS', 'B.S.', 'Master', 'M.Tech', 'MS', 'M.S.',
            'PhD', 'Doctorate', 'Associate', 'Diploma', 'Higher Secondary', 'Secondary'
        ]
        blocks = [b.strip() for b in re.split(r'\n{2,}|\n(?=[A-Z][a-zA-Z\s]+(?:University|College|Institute|School))', text) if b.strip()]
        for block in blocks:
            lines = [l.strip() for l in block.split('\n') if l.strip()]
            if not lines:
                continue
            entry = {
                'institution': lines[0],
                'degree': '',
                'field': '',
                'start_date': '',
                'end_date': '',
                'cgpa': '',
                'percentage': '',
                'relevant_coursework': ''
            }
            for line in lines:
                for kw in degree_keywords:
                    if re.search(rf'\b{re.escape(kw)}\b', line, re.IGNORECASE):
                        entry['degree'] = line
                        break
                if entry['degree']:
                    break
            date_match = re.search(r'\b(20\d{2}|19\d{2})\s*(?:-|–|to)\s*(20\d{2}|19\d{2}|Present|Current)\b', block, re.IGNORECASE)
            if date_match:
                entry['start_date'] = date_match.group(1)
                entry['end_date'] = date_match.group(2)
            cgpa_match = re.search(r'(?:cgpa|gpa)[\s:]*([0-9]\.[0-9]{1,2}(?:\s*/\s*10|\s*/\s*4)?)', block, re.IGNORECASE)
            if cgpa_match:
                entry['cgpa'] = cgpa_match.group(1)
            pct_match = re.search(r'([0-9]{2}(?:\.[0-9]+)?)\s*%', block)
            if pct_match:
                entry['percentage'] = pct_match.group(1) + '%'
            entries.append(entry)
        return entries

    @classmethod
    def extract_experience(cls, text: str) -> List[Dict[str, Any]]:
        entries = []
        if not text:
            return entries
        blocks = [b.strip() for b in re.split(r'\n{2,}|\n(?=[A-Z][a-zA-Z\s]+(?:Inc|LLC|Ltd|Corporation|Company|Technologies|Solutions|Labs))', text) if b.strip()]
        for block in blocks:
            lines = [l.strip() for l in block.split('\n') if l.strip()]
            if not lines:
                continue
            entry = {
                'company': lines[0],
                'position': lines[1] if len(lines) > 1 and len(lines[1].split()) <= 6 else '',
                'location': '',
                'start_date': '',
                'end_date': '',
                'description': '\n'.join(lines[2:]) if len(lines) > 2 else (lines[1] if len(lines) > 1 else '')
            }
            date_match = re.search(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|[0-9]{1,2}/)?\s*(20\d{2}|19\d{2})\s*(?:-|–|to)\s*(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|[0-9]{1,2}/)?\s*(20\d{2}|19\d{2}|Present|Current)\b', block, re.IGNORECASE)
            if date_match:
                entry['start_date'] = date_match.group(2)
                entry['end_date'] = date_match.group(4)
            entries.append(entry)
        return entries

    @classmethod
    def extract_projects(cls, text: str) -> List[Dict[str, Any]]:
        entries = []
        if not text:
            return entries
        blocks = [b.strip() for b in re.split(r'\n{2,}', text) if b.strip()]
        for block in blocks:
            lines = [l.strip() for l in block.split('\n') if l.strip()]
            if not lines:
                continue
            entry = {
                'name': lines[0],
                'description': '\n'.join(lines[1:]) if len(lines) > 1 else lines[0],
                'technologies': '',
                'github': '',
                'live_demo': ''
            }
            tech_match = re.search(r'(?:technologies|tech stack|built with|tools)[\s:]*([^\n]+)', block, re.IGNORECASE)
            if tech_match:
                entry['technologies'] = tech_match.group(1).strip()
            gh_match = re.search(r'(https?://)?(www\.)?github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', block)
            if gh_match:
                entry['github'] = gh_match.group(0)
            demo_match = re.search(r'(https?://[^\s]+)', block)
            if demo_match and (not entry['github'] or demo_match.group(0) != entry['github']):
                entry['live_demo'] = demo_match.group(0)
            entries.append(entry)
        return entries

    @classmethod
    def extract_certifications(cls, text: str) -> List[Dict[str, Any]]:
        entries = []
        if not text:
            return entries
        for line in text.split('\n'):
            line = line.strip().lstrip('•-* ')
            if line:
                entries.append({'certification': line, 'issuer': '', 'date': '', 'credential_url': ''})
        return entries

    @classmethod
    def extract_achievements(cls, text: str) -> List[Dict[str, Any]]:
        entries = []
        if not text:
            return entries
        for line in text.split('\n'):
            line = line.strip().lstrip('•-* ')
            if line:
                entries.append({'title': line, 'description': ''})
        return entries
