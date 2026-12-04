from .base import db, get_utc_now


class JobSource(db.Model):
    __tablename__ = 'job_sources'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    source_type = db.Column(db.String(40), nullable=False, index=True)  # greenhouse | lever | direct | nimblux | rss | partner
    base_url = db.Column(db.String(500), nullable=True)
    config_json = db.Column(db.JSON, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_synced_at = db.Column(db.DateTime, nullable=True)
    sync_status = db.Column(db.String(40), nullable=False, default='idle')
    last_error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    jobs = db.relationship('Job', backref='source', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'source_type': self.source_type,
            'base_url': self.base_url,
            'is_active': bool(self.is_active),
            'last_synced_at': self.last_synced_at.isoformat() if self.last_synced_at else None,
            'sync_status': self.sync_status,
            'last_error': self.last_error,
        }


class Company(db.Model):
    __tablename__ = 'companies'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    slug = db.Column(db.String(160), unique=True, nullable=False, index=True)
    website = db.Column(db.String(300), nullable=True)
    careers_url = db.Column(db.String(400), nullable=True)
    logo_url = db.Column(db.String(400), nullable=True)
    headquarters = db.Column(db.String(150), nullable=True)
    industry = db.Column(db.String(120), nullable=True)
    size_range = db.Column(db.String(60), nullable=True)
    overview = db.Column(db.Text, nullable=True)
    products_json = db.Column(db.JSON, nullable=True)
    required_skills_json = db.Column(db.JSON, nullable=True)
    interview_topics_json = db.Column(db.JSON, nullable=True)
    recent_announcements_json = db.Column(db.JSON, nullable=True)
    candidate_questions_json = db.Column(db.JSON, nullable=True)
    sources_json = db.Column(db.JSON, nullable=True)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    last_researched_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    jobs = db.relationship('Job', backref='company', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'website': self.website,
            'careers_url': self.careers_url,
            'headquarters': self.headquarters,
            'industry': self.industry,
            'size_range': self.size_range,
            'overview': self.overview,
            'products': self.products_json or [],
            'required_skills': self.required_skills_json or [],
            'interview_topics': self.interview_topics_json or [],
            'recent_announcements': self.recent_announcements_json or [],
            'candidate_questions': self.candidate_questions_json or [],
            'sources': self.sources_json or [],
            'is_verified': bool(self.is_verified),
            'last_researched_at': self.last_researched_at.isoformat() if self.last_researched_at else None,
        }


class Job(db.Model):
    __tablename__ = 'jobs'

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey('job_sources.id', ondelete='SET NULL'), nullable=True, index=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id', ondelete='SET NULL'), nullable=True, index=True)
    employer_account_id = db.Column(db.Integer, nullable=True, index=True)
    college_account_id = db.Column(db.Integer, nullable=True, index=True)
    external_id = db.Column(db.String(160), nullable=True, index=True)
    slug = db.Column(db.String(200), unique=True, nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    company_name = db.Column(db.String(150), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    requirements_json = db.Column(db.JSON, nullable=True)
    skills_required_json = db.Column(db.JSON, nullable=True)
    custom_questions_json = db.Column(db.JSON, nullable=True)
    category = db.Column(db.String(50), nullable=False, default='full_time', index=True)
    industry = db.Column(db.String(100), nullable=True, index=True)
    work_mode = db.Column(db.String(30), nullable=False, default='onsite', index=True)  # remote | hybrid | onsite
    city = db.Column(db.String(100), nullable=True, index=True)
    country = db.Column(db.String(100), nullable=True, index=True)
    location_normalized = db.Column(db.String(180), nullable=True)
    salary_min = db.Column(db.Integer, nullable=True)
    salary_max = db.Column(db.Integer, nullable=True)
    salary_currency = db.Column(db.String(10), nullable=False, default='INR')
    stipend_amount = db.Column(db.Integer, nullable=True)
    is_paid = db.Column(db.Boolean, nullable=False, default=True)
    min_experience_years = db.Column(db.Float, nullable=True)
    max_experience_years = db.Column(db.Float, nullable=True)
    freshers_eligible = db.Column(db.Boolean, nullable=False, default=False, index=True)
    degree_requirement = db.Column(db.String(150), nullable=True)
    visa_sponsorship = db.Column(db.Boolean, nullable=True)
    apply_url = db.Column(db.String(500), nullable=False)
    direct_apply_enabled = db.Column(db.Boolean, nullable=False, default=False)
    verified_employer = db.Column(db.Boolean, nullable=False, default=False, index=True)
    source_provenance = db.Column(db.String(120), nullable=False, default='direct')
    content_hash = db.Column(db.String(64), nullable=False, index=True)
    risk_score = db.Column(db.Integer, nullable=False, default=0)
    risk_flags_json = db.Column(db.JSON, nullable=True)
    is_flagged = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(30), nullable=False, default='active', index=True)  # active | expired | paused | removed
    posted_at = db.Column(db.DateTime, default=get_utc_now, index=True)
    expires_at = db.Column(db.DateTime, nullable=True, index=True)
    last_verified_at = db.Column(db.DateTime, default=get_utc_now)
    embedding_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'slug': self.slug,
            'title': self.title,
            'company_id': self.company_id,
            'company_name': self.company_name,
            'description': self.description,
            'requirements': self.requirements_json or [],
            'skills_required': self.skills_required_json or [],
            'custom_questions': self.custom_questions_json or [],
            'category': self.category,
            'industry': self.industry,
            'work_mode': self.work_mode,
            'city': self.city,
            'country': self.country,
            'location_normalized': self.location_normalized or '',
            'salary_min': self.salary_min,
            'salary_max': self.salary_max,
            'salary_currency': self.salary_currency,
            'stipend_amount': self.stipend_amount,
            'is_paid': bool(self.is_paid),
            'min_experience_years': self.min_experience_years,
            'max_experience_years': self.max_experience_years,
            'freshers_eligible': bool(self.freshers_eligible),
            'degree_requirement': self.degree_requirement,
            'visa_sponsorship': self.visa_sponsorship,
            'apply_url': self.apply_url,
            'direct_apply_enabled': bool(self.direct_apply_enabled),
            'verified_employer': bool(self.verified_employer),
            'source_provenance': self.source_provenance,
            'risk_score': self.risk_score or 0,
            'risk_flags': self.risk_flags_json or [],
            'status': self.status,
            'posted_at': self.posted_at.isoformat() if self.posted_at else None,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'last_verified_at': self.last_verified_at.isoformat() if self.last_verified_at else None,
        }


class SavedJob(db.Model):
    __tablename__ = 'saved_jobs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey('jobs.id', ondelete='CASCADE'), nullable=False, index=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'job_id', name='uq_user_saved_job'),
    )


class JobAlert(db.Model):
    __tablename__ = 'job_alerts'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    query = db.Column(db.String(200), nullable=True)
    filters_json = db.Column(db.JSON, nullable=True)
    frequency = db.Column(db.String(20), nullable=False, default='daily')  # instant | daily | weekly
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_sent_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class JobMatch(db.Model):
    __tablename__ = 'job_matches'

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey('jobs.id', ondelete='SET NULL'), nullable=True, index=True)
    job_title = db.Column(db.String(150), nullable=True)
    job_description = db.Column(db.Text, nullable=False)
    match_score = db.Column(db.Integer, nullable=False, default=0)
    score_breakdown = db.Column(db.JSON, nullable=True)
    matched_skills = db.Column(db.JSON, nullable=True)
    missing_skills = db.Column(db.JSON, nullable=True)
    keyword_analysis = db.Column(db.JSON, nullable=True)
    suggestions = db.Column(db.JSON, nullable=True)
    eligibility_passed = db.Column(db.Boolean, nullable=False, default=True)
    eligibility_issues = db.Column(db.JSON, nullable=True)
    feedback_rating = db.Column(db.Integer, nullable=True)  # 1 (thumbs down) / 5 (thumbs up)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'resume_id': self.resume_id,
            'user_id': self.user_id,
            'job_id': self.job_id,
            'job_title': self.job_title,
            'match_score': self.match_score,
            'score_breakdown': self.score_breakdown or {},
            'matched_skills': self.matched_skills or [],
            'missing_skills': self.missing_skills or [],
            'keyword_analysis': self.keyword_analysis or [],
            'suggestions': self.suggestions or [],
            'eligibility_passed': bool(self.eligibility_passed),
            'eligibility_issues': self.eligibility_issues or [],
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class JobReport(db.Model):
    __tablename__ = 'job_reports'

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('jobs.id', ondelete='CASCADE'), nullable=False, index=True)
    reporter_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    reason = db.Column(db.String(80), nullable=False)
    details = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(30), nullable=False, default='pending', index=True)  # pending | reviewed | dismissed | action_taken
    reviewed_by = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CompanyFollow(db.Model):
    __tablename__ = 'company_follows'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id', ondelete='CASCADE'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'company_id', name='uq_user_company_follow'),
    )
