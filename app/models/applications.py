from .base import db, get_utc_now

APPLICATION_STATES = (
    'discovered',
    'matched',
    'preparing',
    'awaiting_information',
    'awaiting_approval',
    'queued',
    'submitting',
    'submitted',
    'submission_uncertain',
    'manual_action_required',
    'failed',
    'interview_scheduled',
    'rejected',
    'offer_received',
    'accepted',
    'withdrawn',
)

KANBAN_COLUMNS = (
    'Saved',
    'Preparing',
    'Applied',
    'Interview',
    'Offer',
    'Rejected',
    'Accepted',
)


class Application(db.Model):
    __tablename__ = 'applications'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey('jobs.id', ondelete='SET NULL'), nullable=True, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey('resumes.id', ondelete='SET NULL'), nullable=True)
    resume_version_id = db.Column(db.Integer, db.ForeignKey('resume_versions.id', ondelete='SET NULL'), nullable=True)
    cover_letter_id = db.Column(db.Integer, db.ForeignKey('cover_letters.id', ondelete='SET NULL'), nullable=True)
    job_title = db.Column(db.String(200), nullable=False)
    company_name = db.Column(db.String(150), nullable=False)
    job_url = db.Column(db.String(500), nullable=True)
    job_description_snapshot = db.Column(db.Text, nullable=True)
    mode = db.Column(db.String(30), nullable=False, default='manual')  # manual | smart | autopilot
    state = db.Column(db.String(40), nullable=False, default='discovered', index=True)
    kanban_column = db.Column(db.String(30), nullable=False, default='Saved', index=True)
    employer_stage = db.Column(db.String(40), nullable=False, default='new_applicants')  # new_applicants | screening | shortlisted | interview | offer | hired | rejected
    compatibility_score = db.Column(db.Integer, nullable=True)
    idempotency_key = db.Column(db.String(120), unique=True, nullable=False, index=True)
    submission_channel = db.Column(db.String(60), nullable=True)
    receipt_json = db.Column(db.JSON, nullable=True)
    recruiter_contact = db.Column(db.String(200), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    interview_at = db.Column(db.DateTime, nullable=True)
    follow_up_at = db.Column(db.DateTime, nullable=True)
    offer_details_json = db.Column(db.JSON, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now, index=True)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    events = db.relationship('ApplicationEvent', backref='application', lazy=True, cascade='all, delete-orphan')
    answers = db.relationship('ApplicationAnswer', backref='application', lazy=True, cascade='all, delete-orphan')
    documents = db.relationship('ApplicationDocument', backref='application', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'job_id': self.job_id,
            'resume_id': self.resume_id,
            'resume_version_id': self.resume_version_id,
            'cover_letter_id': self.cover_letter_id,
            'job_title': self.job_title,
            'company_name': self.company_name,
            'job_url': self.job_url,
            'mode': self.mode,
            'state': self.state,
            'kanban_column': self.kanban_column,
            'employer_stage': self.employer_stage,
            'compatibility_score': self.compatibility_score,
            'idempotency_key': self.idempotency_key,
            'submission_channel': self.submission_channel,
            'receipt': self.receipt_json or {},
            'recruiter_contact': self.recruiter_contact,
            'notes': self.notes or '',
            'interview_at': self.interview_at.isoformat() if self.interview_at else None,
            'follow_up_at': self.follow_up_at.isoformat() if self.follow_up_at else None,
            'offer_details': self.offer_details_json or {},
            'submitted_at': self.submitted_at.isoformat() if self.submitted_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class ApplicationEvent(db.Model):
    __tablename__ = 'application_events'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('applications.id', ondelete='CASCADE'), nullable=False, index=True)
    from_state = db.Column(db.String(40), nullable=True)
    to_state = db.Column(db.String(40), nullable=False)
    actor = db.Column(db.String(60), nullable=False, default='system')
    message = db.Column(db.Text, nullable=True)
    metadata_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class ApplicationAnswer(db.Model):
    __tablename__ = 'application_answers'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('applications.id', ondelete='CASCADE'), nullable=False, index=True)
    question_key = db.Column(db.String(120), nullable=False)
    question_text = db.Column(db.String(500), nullable=False)
    answer_text = db.Column(db.Text, nullable=True)
    source = db.Column(db.String(40), nullable=False, default='profile')  # profile | user_input | missing
    requires_human_input = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class ApplicationDocument(db.Model):
    __tablename__ = 'application_documents'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('applications.id', ondelete='CASCADE'), nullable=False, index=True)
    doc_type = db.Column(db.String(40), nullable=False)  # tailored_resume | cover_letter | receipt
    title = db.Column(db.String(200), nullable=False)
    content_text = db.Column(db.Text, nullable=True)
    content_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class AutopilotSetting(db.Model):
    __tablename__ = 'autopilot_settings'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False, index=True)
    is_enabled = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(20), nullable=False, default='stopped')  # stopped | running | paused
    opt_in_confirmed = db.Column(db.Boolean, nullable=False, default=False)
    opt_in_at = db.Column(db.DateTime, nullable=True)
    mode = db.Column(db.String(30), nullable=False, default='smart')  # manual | smart | autopilot
    target_roles_json = db.Column(db.JSON, nullable=True)
    employment_types_json = db.Column(db.JSON, nullable=True)
    min_compatibility_score = db.Column(db.Integer, nullable=False, default=70)
    min_salary_or_stipend = db.Column(db.Integer, nullable=True)
    paid_only = db.Column(db.Boolean, nullable=False, default=True)
    preferred_locations_json = db.Column(db.JSON, nullable=True)
    remote_only = db.Column(db.Boolean, nullable=False, default=False)
    max_per_day = db.Column(db.Integer, nullable=False, default=5)
    max_per_week = db.Column(db.Integer, nullable=False, default=20)
    allowed_industries_json = db.Column(db.JSON, nullable=True)
    excluded_companies_json = db.Column(db.JSON, nullable=True)
    excluded_titles_json = db.Column(db.JSON, nullable=True)
    tailor_resume = db.Column(db.Boolean, nullable=False, default=True)
    include_cover_letter = db.Column(db.Boolean, nullable=False, default=True)
    require_approval = db.Column(db.Boolean, nullable=False, default=True)
    notify_on_events = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'is_enabled': bool(self.is_enabled),
            'status': self.status,
            'opt_in_confirmed': bool(self.opt_in_confirmed),
            'opt_in_at': self.opt_in_at.isoformat() if self.opt_in_at else None,
            'mode': self.mode,
            'target_roles': self.target_roles_json or [],
            'employment_types': self.employment_types_json or [],
            'min_compatibility_score': self.min_compatibility_score,
            'min_salary_or_stipend': self.min_salary_or_stipend,
            'paid_only': bool(self.paid_only),
            'preferred_locations': self.preferred_locations_json or [],
            'remote_only': bool(self.remote_only),
            'max_per_day': self.max_per_day,
            'max_per_week': self.max_per_week,
            'allowed_industries': self.allowed_industries_json or [],
            'excluded_companies': self.excluded_companies_json or [],
            'excluded_titles': self.excluded_titles_json or [],
            'tailor_resume': bool(self.tailor_resume),
            'include_cover_letter': bool(self.include_cover_letter),
            'require_approval': bool(self.require_approval),
            'notify_on_events': bool(self.notify_on_events),
        }


class AutopilotRun(db.Model):
    __tablename__ = 'autopilot_runs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    status = db.Column(db.String(30), nullable=False, default='completed')
    discovered_count = db.Column(db.Integer, nullable=False, default=0)
    matched_count = db.Column(db.Integer, nullable=False, default=0)
    prepared_count = db.Column(db.Integer, nullable=False, default=0)
    submitted_count = db.Column(db.Integer, nullable=False, default=0)
    manual_required_count = db.Column(db.Integer, nullable=False, default=0)
    summary_json = db.Column(db.JSON, nullable=True)
    started_at = db.Column(db.DateTime, default=get_utc_now)
    finished_at = db.Column(db.DateTime, nullable=True)


class ApplicationApproval(db.Model):
    __tablename__ = 'application_approvals'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('applications.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    status = db.Column(db.String(30), nullable=False, default='pending')  # pending | approved | rejected
    reviewed_at = db.Column(db.DateTime, nullable=True)
    reviewer_note = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
