from .base import db, get_utc_now


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default='user', index=True)  # user | employer | college_admin | moderator | admin
    username = db.Column(db.String(60), unique=True, nullable=True, index=True)
    avatar_url = db.Column(db.String(500), nullable=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    totp_secret_enc = db.Column(db.Text, nullable=True)
    totp_enabled = db.Column(db.Boolean, nullable=False, default=False)
    onboarding_completed = db.Column(db.Boolean, nullable=False, default=False)
    onboarding_step = db.Column(db.Integer, nullable=False, default=1)
    plan_tier = db.Column(db.String(30), nullable=False, default='free')  # free | pro | elite
    ai_credits = db.Column(db.Integer, nullable=False, default=25)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    resumes = db.relationship('Resume', backref='user', lazy=True, cascade='all, delete-orphan')
    profile = db.relationship('UserProfile', backref='user', uselist=False, lazy=True, cascade='all, delete-orphan')
    preferences = db.relationship('UserPreference', backref='user', uselist=False, lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'role': self.role or 'user',
            'username': self.username,
            'avatar_url': self.avatar_url,
            'email_verified': bool(self.email_verified),
            'totp_enabled': bool(self.totp_enabled),
            'onboarding_completed': bool(self.onboarding_completed),
            'onboarding_step': self.onboarding_step or 1,
            'plan_tier': self.plan_tier or 'free',
            'ai_credits': self.ai_credits if self.ai_credits is not None else 25,
            'is_active': bool(self.is_active),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class OAuthAccount(db.Model):
    __tablename__ = 'oauth_accounts'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = db.Column(db.String(40), nullable=False, index=True)  # google | github | gmail | nimblux
    provider_user_id = db.Column(db.String(160), nullable=False)
    provider_email = db.Column(db.String(150), nullable=True)
    access_token_enc = db.Column(db.Text, nullable=True)
    refresh_token_enc = db.Column(db.Text, nullable=True)
    scopes = db.Column(db.String(500), nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)
    metadata_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    __table_args__ = (
        db.UniqueConstraint('provider', 'provider_user_id', name='uq_oauth_provider_uid'),
    )


class AuthToken(db.Model):
    __tablename__ = 'auth_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    purpose = db.Column(db.String(40), nullable=False, index=True)  # email_otp | password_reset | extension_token
    token_hash = db.Column(db.String(255), nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class UserProfile(db.Model):
    __tablename__ = 'user_profiles'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=True)
    headline = db.Column(db.String(200), nullable=True)
    phone = db.Column(db.String(40), nullable=True)
    location = db.Column(db.String(120), nullable=True)
    summary = db.Column(db.Text, nullable=True)
    career_goals = db.Column(db.Text, nullable=True)
    work_authorization = db.Column(db.String(120), nullable=True)
    notice_period = db.Column(db.String(60), nullable=True)
    availability = db.Column(db.String(80), nullable=True)
    expected_salary_min = db.Column(db.Integer, nullable=True)
    expected_salary_max = db.Column(db.Integer, nullable=True)
    salary_currency = db.Column(db.String(10), nullable=False, default='INR')
    github_url = db.Column(db.String(300), nullable=True)
    linkedin_url = db.Column(db.String(300), nullable=True)
    portfolio_url = db.Column(db.String(300), nullable=True)
    other_links_json = db.Column(db.JSON, nullable=True)
    confirmed_json = db.Column(db.JSON, nullable=True)
    is_public = db.Column(db.Boolean, nullable=False, default=False)
    open_to_work = db.Column(db.Boolean, nullable=False, default=True)
    allow_indexing = db.Column(db.Boolean, nullable=False, default=False)
    completeness_pct = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'full_name': self.full_name or '',
            'headline': self.headline or '',
            'phone': self.phone or '',
            'location': self.location or '',
            'summary': self.summary or '',
            'career_goals': self.career_goals or '',
            'work_authorization': self.work_authorization or '',
            'notice_period': self.notice_period or '',
            'availability': self.availability or '',
            'expected_salary_min': self.expected_salary_min,
            'expected_salary_max': self.expected_salary_max,
            'salary_currency': self.salary_currency or 'INR',
            'github_url': self.github_url or '',
            'linkedin_url': self.linkedin_url or '',
            'portfolio_url': self.portfolio_url or '',
            'other_links': self.other_links_json or [],
            'confirmed_data': self.confirmed_json or {},
            'is_public': bool(self.is_public),
            'open_to_work': bool(self.open_to_work),
            'allow_indexing': bool(self.allow_indexing),
            'completeness_pct': self.completeness_pct or 0,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class UserPreference(db.Model):
    __tablename__ = 'user_preferences'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False, index=True)
    target_roles_json = db.Column(db.JSON, nullable=True)
    preferred_industries_json = db.Column(db.JSON, nullable=True)
    preferred_locations_json = db.Column(db.JSON, nullable=True)
    remote_preference = db.Column(db.String(30), nullable=False, default='any')  # remote | hybrid | onsite | any
    employment_types_json = db.Column(db.JSON, nullable=True)
    interview_prefs_json = db.Column(db.JSON, nullable=True)
    application_prefs_json = db.Column(db.JSON, nullable=True)
    saved_searches_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'target_roles': self.target_roles_json or [],
            'preferred_industries': self.preferred_industries_json or [],
            'preferred_locations': self.preferred_locations_json or [],
            'remote_preference': self.remote_preference or 'any',
            'employment_types': self.employment_types_json or [],
            'interview_prefs': self.interview_prefs_json or {},
            'application_prefs': self.application_prefs_json or {},
            'saved_searches': self.saved_searches_json or [],
        }


class UserSkill(db.Model):
    __tablename__ = 'user_skills'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False, index=True)
    category = db.Column(db.String(50), nullable=False, default='general')
    proficiency = db.Column(db.String(30), nullable=True)
    years_experience = db.Column(db.Float, nullable=True)
    verified_source = db.Column(db.String(30), nullable=False, default='manual')
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Education(db.Model):
    __tablename__ = 'education'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    institution = db.Column(db.String(200), nullable=False)
    degree = db.Column(db.String(150), nullable=True)
    field = db.Column(db.String(150), nullable=True)
    start_year = db.Column(db.String(20), nullable=True)
    end_year = db.Column(db.String(20), nullable=True)
    gpa = db.Column(db.String(30), nullable=True)
    percentage = db.Column(db.String(30), nullable=True)
    coursework = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Experience(db.Model):
    __tablename__ = 'experience'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    company = db.Column(db.String(150), nullable=False)
    position = db.Column(db.String(150), nullable=False)
    employment_type = db.Column(db.String(40), nullable=True)
    location = db.Column(db.String(120), nullable=True)
    start_date = db.Column(db.String(30), nullable=True)
    end_date = db.Column(db.String(30), nullable=True)
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Project(db.Model):
    __tablename__ = 'projects'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(180), nullable=False)
    technologies = db.Column(db.String(300), nullable=True)
    github_url = db.Column(db.String(300), nullable=True)
    live_url = db.Column(db.String(300), nullable=True)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Certification(db.Model):
    __tablename__ = 'certifications'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(180), nullable=False)
    issuer = db.Column(db.String(150), nullable=True)
    issue_date = db.Column(db.String(30), nullable=True)
    credential_url = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class UserConsent(db.Model):
    __tablename__ = 'user_consents'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    consent_type = db.Column(db.String(60), nullable=False, index=True)  # autopilot | gmail_oauth | public_profile | analytics | ai_training_opt_in
    granted = db.Column(db.Boolean, nullable=False, default=False)
    scope_json = db.Column(db.JSON, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    granted_at = db.Column(db.DateTime, nullable=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'

    id = db.Column(db.Integer, primary_key=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    resource_type = db.Column(db.String(60), nullable=True)
    resource_id = db.Column(db.String(80), nullable=True)
    details_json = db.Column(db.JSON, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'actor_user_id': self.actor_user_id,
            'action': self.action,
            'resource_type': self.resource_type,
            'resource_id': self.resource_id,
            'details': self.details_json or {},
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
