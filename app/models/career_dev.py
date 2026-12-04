from .base import db, get_utc_now


class InterviewSession(db.Model):
    __tablename__ = 'interview_sessions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    role = db.Column(db.String(120), nullable=False)
    company_name = db.Column(db.String(120), nullable=True)
    interview_type = db.Column(db.String(40), nullable=False, default='technical')  # technical | hr | behavioral | internship | resume | system_design | coding
    difficulty = db.Column(db.String(30), nullable=False, default='intermediate')
    duration_minutes = db.Column(db.Integer, nullable=False, default=20)
    modality = db.Column(db.String(20), nullable=False, default='text')  # text | voice | video
    media_consent_granted = db.Column(db.Boolean, nullable=False, default=False)
    questions_json = db.Column(db.JSON, nullable=True)
    transcript_json = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(30), nullable=False, default='active')  # active | completed
    overall_score = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    completed_at = db.Column(db.DateTime, nullable=True)

    feedback = db.relationship('InterviewFeedback', backref='session', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'role': self.role,
            'company_name': self.company_name,
            'interview_type': self.interview_type,
            'difficulty': self.difficulty,
            'duration_minutes': self.duration_minutes,
            'modality': self.modality,
            'questions': self.questions_json or [],
            'transcript': self.transcript_json or [],
            'status': self.status,
            'overall_score': self.overall_score,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }


class InterviewFeedback(db.Model):
    __tablename__ = 'interview_feedback'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('interview_sessions.id', ondelete='CASCADE'), nullable=False, index=True)
    question_index = db.Column(db.Integer, nullable=False, default=0)
    relevance_score = db.Column(db.Integer, nullable=False, default=0)
    accuracy_score = db.Column(db.Integer, nullable=False, default=0)
    completeness_score = db.Column(db.Integer, nullable=False, default=0)
    clarity_score = db.Column(db.Integer, nullable=False, default=0)
    strengths_json = db.Column(db.JSON, nullable=True)
    improvements_json = db.Column(db.JSON, nullable=True)
    sample_answer = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CareerRoadmap(db.Model):
    __tablename__ = 'career_roadmaps'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    target_role = db.Column(db.String(150), nullable=False)
    horizon = db.Column(db.String(30), nullable=False, default='6-month')  # 30-day | 60-day | 90-day | 6-month | 1-year
    existing_skills_json = db.Column(db.JSON, nullable=True)
    missing_skills_json = db.Column(db.JSON, nullable=True)
    milestones_json = db.Column(db.JSON, nullable=True)
    resources_json = db.Column(db.JSON, nullable=True)
    progress_pct = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'target_role': self.target_role,
            'horizon': self.horizon,
            'existing_skills': self.existing_skills_json or [],
            'missing_skills': self.missing_skills_json or [],
            'milestones': self.milestones_json or [],
            'resources': self.resources_json or [],
            'progress_pct': self.progress_pct,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class LearningProgress(db.Model):
    __tablename__ = 'learning_progress'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    module_slug = db.Column(db.String(80), nullable=False, index=True)
    challenge_id = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(30), nullable=False, default='completed')
    score = db.Column(db.Integer, nullable=False, default=100)
    streak_days = db.Column(db.Integer, nullable=False, default=1)
    badges_json = db.Column(db.JSON, nullable=True)
    completed_at = db.Column(db.DateTime, default=get_utc_now)


class AssessmentAttempt(db.Model):
    __tablename__ = 'assessments'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    total_questions = db.Column(db.Integer, nullable=False, default=0)
    correct_answers = db.Column(db.Integer, nullable=False, default=0)
    score_pct = db.Column(db.Integer, nullable=False, default=0)
    answers_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class GitHubAnalysis(db.Model):
    __tablename__ = 'github_analyses'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    github_username = db.Column(db.String(100), nullable=False, index=True)
    analysis_json = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class PortfolioSite(db.Model):
    __tablename__ = 'portfolio_sites'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False, index=True)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    template = db.Column(db.String(40), nullable=False, default='modern')
    is_published = db.Column(db.Boolean, nullable=False, default=False)
    allow_indexing = db.Column(db.Boolean, nullable=False, default=False)
    data_json = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'slug': self.slug,
            'template': self.template,
            'is_published': bool(self.is_published),
            'allow_indexing': bool(self.allow_indexing),
            'data': self.data_json or {},
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
