from .base import db, get_utc_now


class Resume(db.Model):
    __tablename__ = 'resumes'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    title = db.Column(db.String(150), nullable=False, default='Untitled Resume')
    filename = db.Column(db.String(255), nullable=True)
    raw_text = db.Column(db.Text, nullable=True)
    structured_data = db.Column(db.JSON, nullable=True)
    template = db.Column(db.String(40), nullable=False, default='modern')
    section_order_json = db.Column(db.JSON, nullable=True)
    custom_sections_json = db.Column(db.JSON, nullable=True)
    style_settings_json = db.Column(db.JSON, nullable=True)
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    share_slug = db.Column(db.String(80), unique=True, nullable=True, index=True)
    is_public_shared = db.Column(db.Boolean, nullable=False, default=False)
    source_format = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    analyses = db.relationship('ResumeAnalysis', backref='resume', lazy=True, cascade='all, delete-orphan')
    job_matches = db.relationship('JobMatch', backref='resume', lazy=True, cascade='all, delete-orphan')
    suggestions = db.relationship('ResumeSuggestion', backref='resume', lazy=True, cascade='all, delete-orphan')
    versions = db.relationship('ResumeVersion', backref='resume', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'title': self.title,
            'filename': self.filename,
            'raw_text': self.raw_text,
            'structured_data': self.structured_data or {},
            'template': self.template or 'modern',
            'section_order': self.section_order_json or ['summary', 'skills', 'experience', 'projects', 'education', 'certifications', 'achievements'],
            'custom_sections': self.custom_sections_json or [],
            'style_settings': self.style_settings_json or {},
            'is_primary': bool(self.is_primary),
            'share_slug': self.share_slug,
            'is_public_shared': bool(self.is_public_shared),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class ResumeVersion(db.Model):
    __tablename__ = 'resume_versions'

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id', ondelete='CASCADE'), nullable=False, index=True)
    version_number = db.Column(db.Integer, nullable=False, default=1)
    label = db.Column(db.String(150), nullable=False, default='Snapshot')
    target_job_id = db.Column(db.Integer, nullable=True, index=True)
    structured_data = db.Column(db.JSON, nullable=False)
    raw_text = db.Column(db.Text, nullable=True)
    diff_summary_json = db.Column(db.JSON, nullable=True)
    created_by_ai = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'resume_id': self.resume_id,
            'version_number': self.version_number,
            'label': self.label,
            'target_job_id': self.target_job_id,
            'structured_data': self.structured_data or {},
            'diff_summary': self.diff_summary_json or {},
            'created_by_ai': bool(self.created_by_ai),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class ResumeAnalysis(db.Model):
    __tablename__ = 'resume_analyses'

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id'), nullable=False, index=True)
    overall_score = db.Column(db.Integer, nullable=False, default=0)
    content_score = db.Column(db.Integer, nullable=False, default=0)
    skills_score = db.Column(db.Integer, nullable=False, default=0)
    projects_score = db.Column(db.Integer, nullable=False, default=0)
    experience_score = db.Column(db.Integer, nullable=False, default=0)
    education_score = db.Column(db.Integer, nullable=False, default=0)
    formatting_score = db.Column(db.Integer, nullable=False, default=0)
    completeness_score = db.Column(db.Integer, nullable=False, default=0)
    ats_style_score = db.Column(db.Integer, nullable=False, default=0)
    score_breakdown = db.Column(db.JSON, nullable=True)
    strengths = db.Column(db.JSON, nullable=True)
    weaknesses = db.Column(db.JSON, nullable=True)
    missing_items = db.Column(db.JSON, nullable=True)
    ats_issues = db.Column(db.JSON, nullable=True)
    grammar_issues = db.Column(db.JSON, nullable=True)
    readability_score = db.Column(db.Integer, nullable=True)
    report_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'resume_id': self.resume_id,
            'overall_score': self.overall_score,
            'content_score': self.content_score,
            'skills_score': self.skills_score,
            'projects_score': self.projects_score,
            'experience_score': self.experience_score,
            'education_score': self.education_score,
            'formatting_score': self.formatting_score,
            'completeness_score': self.completeness_score,
            'ats_style_score': self.ats_style_score,
            'score_breakdown': self.score_breakdown or {},
            'strengths': self.strengths or [],
            'weaknesses': self.weaknesses or [],
            'missing_items': self.missing_items or [],
            'ats_issues': self.ats_issues or [],
            'grammar_issues': self.grammar_issues or [],
            'readability_score': self.readability_score,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class ResumeSuggestion(db.Model):
    __tablename__ = 'resume_suggestions'

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id'), nullable=False, index=True)
    section = db.Column(db.String(50), nullable=False)
    issue = db.Column(db.String(255), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    suggestion = db.Column(db.Text, nullable=False)
    example_improvement = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'resume_id': self.resume_id,
            'section': self.section,
            'issue': self.issue,
            'reason': self.reason,
            'suggestion': self.suggestion,
            'example_improvement': self.example_improvement,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class CoverLetter(db.Model):
    __tablename__ = 'cover_letters'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id', ondelete='SET NULL'), nullable=True)
    job_id = db.Column(db.Integer, nullable=True, index=True)
    company_name = db.Column(db.String(150), nullable=True)
    job_title = db.Column(db.String(150), nullable=True)
    tool_type = db.Column(db.String(50), nullable=False, default='cover_letter')
    tone = db.Column(db.String(40), nullable=False, default='professional')
    language = db.Column(db.String(20), nullable=False, default='en')
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'resume_id': self.resume_id,
            'job_id': self.job_id,
            'company_name': self.company_name,
            'job_title': self.job_title,
            'tool_type': self.tool_type,
            'tone': self.tone,
            'language': self.language,
            'content': self.content,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
