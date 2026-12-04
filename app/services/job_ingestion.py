import hashlib
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

from ..config import Config
from ..models import Company, Job, JobSource, db
from ..utils.helpers import slugify
from ..utils.security import is_safe_public_url, sanitize_untrusted_text
from .parser import ResumeParser


SCAM_PHRASES = [
    (r'(?i)\b(registration\s+fee|security\s+deposit|training\s+fee|pay\s+to\s+apply|refundable\s+deposit)\b', 'Requests upfront payment or fee', 45),
    (r'(?i)\b(share\s+(?:your\s+)?(?:otp|bank\s+pin|cvv|aadhaar|pan\s+card\s+copy)|send\s+money|upi\s+transfer)\b', 'Requests sensitive financial or identity credentials', 50),
    (r'(?i)\b(earn\s+\$?\d{4,}\s+per\s+day|guaranteed\s+\$?\d+,?000\s+weekly\s+no\s+experience)\b', 'Unrealistic compensation claim', 35),
    (r'(?i)\b(whatsapp\s+only\s+for\s+urgent\s+hiring\s+fee|telegram\s+payment)\b', 'Suspicious off-platform payment/contact pattern', 40),
]


def compute_text_embedding(text: str, dims: int = 64) -> List[float]:
    """
    Lightweight deterministic semantic hashing vector (cosine-comparable) for local SQLite
    and pgvector-compatible storage without external model calls.
    """
    vec = [0.0] * dims
    tokens = re.findall(r'[a-zA-Z0-9\+#]{2,}', (text or '').lower())
    if not tokens:
        return vec
    for tok in tokens:
        h = int(hashlib.md5(tok.encode('utf-8')).hexdigest(), 16)
        idx = h % dims
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return max(0.0, min(1.0, (dot / (na * nb) + 1.0) / 2.0))


def assess_job_risk(title: str, company_name: str, description: str, apply_url: str, salary_min: Optional[int] = None) -> Dict[str, Any]:
    """Detect scam warning signs and return explainable risk indicators (never auto-condemns without review)."""
    flags: List[str] = []
    score = 0
    combined = f'{title}\n{company_name}\n{description}'

    for pattern, reason, pts in SCAM_PHRASES:
        if re.search(pattern, combined):
            flags.append(reason)
            score += pts

    if apply_url:
        lower_url = apply_url.lower()
        if lower_url.startswith('http://') and 'localhost' not in lower_url:
            flags.append('Unencrypted HTTP application link (not HTTPS)')
            score += 15
        if any(short in lower_url for short in ['bit.ly/', 'tinyurl.com/', 't.co/']):
            flags.append('Uses shortened redirect URL instead of official careers domain')
            score += 20

    if re.search(r'(?i)@(gmail|yahoo|hotmail|outlook)\.com', description or '') and not apply_url:
        flags.append('Only personal webmail contact provided without official company domain')
        score += 15

    score = min(100, score)
    return {
        'risk_score': score,
        'risk_flags': flags,
        'is_flagged': score >= 35,
    }


def classify_category(title: str, description: str, requested_category: Optional[str] = None) -> str:
    if requested_category:
        return requested_category
    text = f'{title} {description}'.lower()
    if 'fellowship' in text:
        return 'fellowship'
    if 'apprenticeship' in text:
        return 'apprenticeship'
    if 'intern' in text:
        return 'paid_internship' if ('stipend' in text or 'paid' in text) else 'internship'
    if 'freelance' in text or 'contract' in text:
        return 'freelance'
    if 'part-time' in text or 'part time' in text:
        return 'part_time'
    if 'graduate' in text or 'new grad' in text or 'fresher' in text:
        return 'graduate'
    if 'campus' in text:
        return 'campus'
    return 'full_time'


def normalize_work_mode(location: str, description: str = '') -> str:
    txt = f'{location} {description}'.lower()
    if 'remote' in txt or 'work from home' in txt or 'wfh' in txt:
        return 'remote'
    if 'hybrid' in txt:
        return 'hybrid'
    return 'onsite'


class JobIngestionService:
    """Legitimate public job feed ingestion (Greenhouse, Lever, Direct, NIMBLUX) + normalization + cleanup."""

    @classmethod
    def upsert_job(cls, payload: Dict[str, Any], source: Optional[JobSource] = None) -> tuple[Job, bool]:
        title = sanitize_untrusted_text(payload.get('title', ''), max_len=200)
        company_name = sanitize_untrusted_text(payload.get('company_name', ''), max_len=150)
        description = sanitize_untrusted_text(payload.get('description', ''), max_len=15000)
        apply_url = (payload.get('apply_url') or '').strip()

        if not title or not company_name or not description or not apply_url:
            raise ValueError('Job title, company_name, description, and apply_url are required.')

        content_hash = hashlib.sha256(f'{title.lower()}|{company_name.lower()}|{apply_url.lower()}'.encode('utf-8')).hexdigest()
        existing = Job.query.filter_by(content_hash=content_hash).first()

        skills_extracted = payload.get('skills_required') or ResumeParser.extract_skills(f'{title}\n{description}').get('all', [])
        loc_raw = (payload.get('location') or payload.get('city') or 'Remote').strip()
        work_mode = payload.get('work_mode') or normalize_work_mode(loc_raw, description)
        category = classify_category(title, description, payload.get('category'))
        risk = assess_job_risk(title, company_name, description, apply_url, payload.get('salary_min'))

        # Link or create Company profile
        comp_slug = slugify(company_name)
        company = Company.query.filter_by(slug=comp_slug).first()
        if not company:
            company = Company(
                name=company_name,
                slug=comp_slug,
                website=payload.get('company_website'),
                careers_url=payload.get('careers_url') or apply_url,
                industry=payload.get('industry'),
                headquarters=loc_raw,
                is_verified=bool(payload.get('verified_employer', False)),
            )
            db.session.add(company)
            db.session.flush()

        embedding = compute_text_embedding(f'{title} {company_name} {" ".join(skills_extracted)} {description[:1500]}')
        now = datetime.now(timezone.utc)

        if existing:
            existing.description = description
            existing.skills_required_json = skills_extracted
            existing.work_mode = work_mode
            existing.category = category
            existing.last_verified_at = now
            existing.risk_score = risk['risk_score']
            existing.risk_flags_json = risk['risk_flags']
            existing.is_flagged = risk['is_flagged']
            existing.embedding_json = embedding
            existing.status = payload.get('status', existing.status)
            db.session.commit()
            return existing, False

        base_slug = slugify(f'{title}-{company_name}')
        unique_slug = f'{base_slug}-{content_hash[:6]}'
        city = payload.get('city') or (loc_raw.split(',')[0].strip() if ',' in loc_raw else loc_raw)
        country = payload.get('country') or (loc_raw.split(',')[-1].strip() if ',' in loc_raw else '')

        job = Job(
            source_id=source.id if source else None,
            company_id=company.id,
            employer_account_id=payload.get('employer_account_id'),
            college_account_id=payload.get('college_account_id'),
            external_id=str(payload.get('external_id') or content_hash[:12]),
            slug=unique_slug,
            title=title,
            company_name=company_name,
            description=description,
            requirements_json=payload.get('requirements', []),
            skills_required_json=skills_extracted,
            custom_questions_json=payload.get('custom_questions', []),
            category=category,
            industry=payload.get('industry'),
            work_mode=work_mode,
            city=city,
            country=country,
            location_normalized=loc_raw,
            salary_min=payload.get('salary_min'),
            salary_max=payload.get('salary_max'),
            salary_currency=payload.get('salary_currency', 'INR'),
            stipend_amount=payload.get('stipend_amount'),
            is_paid=bool(payload.get('is_paid', True)),
            min_experience_years=payload.get('min_experience_years'),
            max_experience_years=payload.get('max_experience_years'),
            freshers_eligible=bool(payload.get('freshers_eligible', 'fresher' in description.lower() or 'intern' in title.lower() or 'entry' in title.lower())),
            degree_requirement=payload.get('degree_requirement'),
            visa_sponsorship=payload.get('visa_sponsorship'),
            apply_url=apply_url,
            direct_apply_enabled=bool(payload.get('direct_apply_enabled', False)),
            verified_employer=bool(payload.get('verified_employer', False)),
            source_provenance=payload.get('source_provenance') or (source.name if source else 'direct'),
            content_hash=content_hash,
            risk_score=risk['risk_score'],
            risk_flags_json=risk['risk_flags'],
            is_flagged=risk['is_flagged'],
            status=payload.get('status', 'active'),
            posted_at=payload.get('posted_at') or now,
            expires_at=payload.get('expires_at') or (now + timedelta(days=45)),
            last_verified_at=now,
            embedding_json=embedding,
        )
        db.session.add(job)
        db.session.commit()
        return job, True

    @classmethod
    def sync_greenhouse_board(cls, board_token: str, source: Optional[JobSource] = None) -> Dict[str, int]:
        token = re.sub(r'[^a-zA-Z0-9_-]', '', board_token or '')
        if not token:
            raise ValueError('Invalid Greenhouse board token.')
        url = f'https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true'
        ok, err = is_safe_public_url(url)
        if not ok:
            raise ValueError(f'Unsafe feed URL: {err}')
        resp = requests.get(url, timeout=15, headers={'User-Agent': 'CareerLense-JobSync/2.0'})
        resp.raise_for_status()
        data = resp.json()
        created = updated = 0
        for item in data.get('jobs', [])[:100]:
            loc = (item.get('location') or {}).get('name', 'Remote')
            content_html = item.get('content', '') or ''
            plain_desc = re.sub(r'<[^>]+>', ' ', content_html)
            plain_desc = re.sub(r'\s+', ' ', plain_desc).strip() or item.get('title', '')
            _, is_new = cls.upsert_job({
                'external_id': item.get('id'),
                'title': item.get('title', ''),
                'company_name': token.replace('-', ' ').title(),
                'description': plain_desc,
                'location': loc,
                'apply_url': item.get('absolute_url', ''),
                'source_provenance': f'greenhouse:{token}',
            }, source=source)
            if is_new:
                created += 1
            else:
                updated += 1
        return {'created': created, 'updated': updated}

    @classmethod
    def sync_lever_board(cls, company_slug: str, source: Optional[JobSource] = None) -> Dict[str, int]:
        slug = re.sub(r'[^a-zA-Z0-9_-]', '', company_slug or '')
        if not slug:
            raise ValueError('Invalid Lever company slug.')
        url = f'https://api.lever.co/v0/postings/{slug}?mode=json'
        ok, err = is_safe_public_url(url)
        if not ok:
            raise ValueError(f'Unsafe feed URL: {err}')
        resp = requests.get(url, timeout=15, headers={'User-Agent': 'CareerLense-JobSync/2.0'})
        resp.raise_for_status()
        items = resp.json()
        created = updated = 0
        for item in (items if isinstance(items, list) else [])[:100]:
            cats = item.get('categories') or {}
            loc = cats.get('location') or 'Remote'
            desc = item.get('descriptionPlain') or item.get('description') or item.get('text', '')
            _, is_new = cls.upsert_job({
                'external_id': item.get('id'),
                'title': item.get('text', ''),
                'company_name': slug.replace('-', ' ').title(),
                'description': desc,
                'location': loc,
                'apply_url': item.get('hostedUrl') or item.get('applyUrl', ''),
                'source_provenance': f'lever:{slug}',
            }, source=source)
            if is_new:
                created += 1
            else:
                updated += 1
        return {'created': created, 'updated': updated}

    @classmethod
    def expire_stale_jobs(cls) -> int:
        now = datetime.now(timezone.utc)
        stale = Job.query.filter(Job.status == 'active', Job.expires_at.isnot(None), Job.expires_at < now).all()
        for j in stale:
            j.status = 'expired'
        if stale:
            db.session.commit()
        return len(stale)
