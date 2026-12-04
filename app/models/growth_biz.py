from .base import db, get_utc_now


class EmployerAccount(db.Model):
    __tablename__ = 'employer_accounts'

    id = db.Column(db.Integer, primary_key=True)
    owner_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id', ondelete='SET NULL'), nullable=True)
    company_name = db.Column(db.String(150), nullable=False)
    work_email = db.Column(db.String(150), nullable=False)
    website = db.Column(db.String(300), nullable=True)
    verification_status = db.Column(db.String(30), nullable=False, default='pending')  # pending | verified | rejected
    plan_tier = db.Column(db.String(30), nullable=False, default='recruiter_free')
    created_at = db.Column(db.DateTime, default=get_utc_now)


class EmployerMember(db.Model):
    __tablename__ = 'employer_members'

    id = db.Column(db.Integer, primary_key=True)
    employer_account_id = db.Column(db.Integer, db.ForeignKey('employer_accounts.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    role = db.Column(db.String(30), nullable=False, default='recruiter')  # admin | recruiter | interviewer | viewer
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CollegeAccount(db.Model):
    __tablename__ = 'college_accounts'

    id = db.Column(db.Integer, primary_key=True)
    admin_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    city = db.Column(db.String(100), nullable=True)
    website = db.Column(db.String(300), nullable=True)
    departments_json = db.Column(db.JSON, nullable=True)
    verification_status = db.Column(db.String(30), nullable=False, default='pending')
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CollegeMember(db.Model):
    __tablename__ = 'college_members'

    id = db.Column(db.Integer, primary_key=True)
    college_account_id = db.Column(db.Integer, db.ForeignKey('college_accounts.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    role = db.Column(db.String(30), nullable=False, default='student')  # tpo_admin | dept_coordinator | student
    department = db.Column(db.String(100), nullable=True)
    graduation_year = db.Column(db.Integer, nullable=True)
    cgpa = db.Column(db.Float, nullable=True)
    active_backlogs = db.Column(db.Integer, nullable=False, default=0)
    consent_share_profile = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class PlacementDrive(db.Model):
    __tablename__ = 'placement_drives'

    id = db.Column(db.Integer, primary_key=True)
    college_account_id = db.Column(db.Integer, db.ForeignKey('college_accounts.id', ondelete='CASCADE'), nullable=False, index=True)
    company_name = db.Column(db.String(150), nullable=False)
    role_title = db.Column(db.String(180), nullable=False)
    package_lpa = db.Column(db.Float, nullable=True)
    min_cgpa = db.Column(db.Float, nullable=True)
    allowed_departments_json = db.Column(db.JSON, nullable=True)
    max_backlogs = db.Column(db.Integer, nullable=False, default=0)
    drive_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(30), nullable=False, default='upcoming')
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Notification(db.Model):
    __tablename__ = 'notifications'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    event_type = db.Column(db.String(60), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    link_url = db.Column(db.String(300), nullable=True)
    channel = db.Column(db.String(30), nullable=False, default='in_app')  # in_app | email | push | whatsapp | telegram
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=get_utc_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'event_type': self.event_type,
            'title': self.title,
            'body': self.body,
            'link_url': self.link_url,
            'channel': self.channel,
            'is_read': bool(self.is_read),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class NotificationPreference(db.Model):
    __tablename__ = 'notification_preferences'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False, index=True)
    in_app_enabled = db.Column(db.Boolean, nullable=False, default=True)
    email_enabled = db.Column(db.Boolean, nullable=False, default=True)
    push_enabled = db.Column(db.Boolean, nullable=False, default=False)
    digest_frequency = db.Column(db.String(20), nullable=False, default='daily')
    quiet_hours_start = db.Column(db.String(10), nullable=True)  # HH:MM
    quiet_hours_end = db.Column(db.String(10), nullable=True)
    unsubscribed_all = db.Column(db.Boolean, nullable=False, default=False)
    push_subscription_json = db.Column(db.JSON, nullable=True)


class Subscription(db.Model):
    __tablename__ = 'subscriptions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    plan_code = db.Column(db.String(40), nullable=False)  # free | pro | elite | recruiter | college
    status = db.Column(db.String(30), nullable=False, default='active')  # active | cancelled | past_due | pending
    provider = db.Column(db.String(30), nullable=False, default='razorpay')
    provider_subscription_id = db.Column(db.String(120), nullable=True, index=True)
    amount_inr = db.Column(db.Integer, nullable=False, default=0)
    current_period_start = db.Column(db.DateTime, default=get_utc_now)
    current_period_end = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Payment(db.Model):
    __tablename__ = 'payments'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    subscription_id = db.Column(db.Integer, db.ForeignKey('subscriptions.id', ondelete='SET NULL'), nullable=True)
    provider = db.Column(db.String(30), nullable=False, default='razorpay')
    order_id = db.Column(db.String(120), unique=True, nullable=False, index=True)
    payment_id = db.Column(db.String(120), unique=True, nullable=True)
    amount_paise = db.Column(db.Integer, nullable=False, default=0)
    currency = db.Column(db.String(10), nullable=False, default='INR')
    purpose = db.Column(db.String(60), nullable=False, default='subscription')
    promo_code = db.Column(db.String(40), nullable=True)
    status = db.Column(db.String(30), nullable=False, default='created')  # created | verified | failed | refunded
    invoice_number = db.Column(db.String(60), unique=True, nullable=True)
    metadata_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CreditTransaction(db.Model):
    __tablename__ = 'credit_transactions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    delta = db.Column(db.Integer, nullable=False)
    balance_after = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(120), nullable=False)
    reference_id = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class Referral(db.Model):
    __tablename__ = 'referrals'

    id = db.Column(db.Integer, primary_key=True)
    referrer_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    referred_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    code = db.Column(db.String(40), nullable=False, index=True)
    campaign = db.Column(db.String(60), nullable=False, default='standard')  # standard | nimblux | campus_ambassador
    status = db.Column(db.String(30), nullable=False, default='pending')  # pending | verified | rewarded | rejected_fraud
    reward_credits = db.Column(db.Integer, nullable=False, default=0)
    ip_hash = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class BlogPost(db.Model):
    __tablename__ = 'blog_posts'

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(180), unique=True, nullable=False, index=True)
    title = db.Column(db.String(220), nullable=False)
    excerpt = db.Column(db.Text, nullable=True)
    content_html = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), nullable=False, index=True)
    tags_json = db.Column(db.JSON, nullable=True)
    author_name = db.Column(db.String(100), nullable=False, default='CareerLense Editorial')
    featured_image = db.Column(db.String(400), nullable=True)
    seo_title = db.Column(db.String(220), nullable=True)
    seo_description = db.Column(db.String(320), nullable=True)
    status = db.Column(db.String(20), nullable=False, default='draft', index=True)  # draft | scheduled | published
    published_at = db.Column(db.DateTime, nullable=True)
    history_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'slug': self.slug,
            'title': self.title,
            'excerpt': self.excerpt,
            'content_html': self.content_html,
            'category': self.category,
            'tags': self.tags_json or [],
            'author_name': self.author_name,
            'featured_image': self.featured_image,
            'seo_title': self.seo_title or self.title,
            'seo_description': self.seo_description or self.excerpt,
            'status': self.status,
            'published_at': self.published_at.isoformat() if self.published_at else None,
        }


class Integration(db.Model):
    __tablename__ = 'integrations'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = db.Column(db.String(40), nullable=False)  # gmail | github | nimblux | whatsapp | telegram
    status = db.Column(db.String(30), nullable=False, default='disconnected')
    config_json = db.Column(db.JSON, nullable=True)
    last_synced_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class SupportTicket(db.Model):
    __tablename__ = 'support_tickets'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    email = db.Column(db.String(150), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), nullable=False, default='open')  # open | in_progress | resolved | closed
    admin_reply = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class AIUsageLog(db.Model):
    __tablename__ = 'ai_usage_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    agent_name = db.Column(db.String(60), nullable=False, index=True)
    provider = db.Column(db.String(30), nullable=False)
    model_name = db.Column(db.String(60), nullable=True)
    tokens_estimated = db.Column(db.Integer, nullable=False, default=0)
    cost_usd_estimated = db.Column(db.Float, nullable=False, default=0.0)
    latency_ms = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default='success')
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now, index=True)


class BackgroundJob(db.Model):
    __tablename__ = 'background_jobs'

    id = db.Column(db.Integer, primary_key=True)
    task_type = db.Column(db.String(60), nullable=False, index=True)
    payload_json = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(30), nullable=False, default='queued', index=True)  # queued | running | completed | failed | dead
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=3)
    run_after = db.Column(db.DateTime, default=get_utc_now, index=True)
    last_error = db.Column(db.Text, nullable=True)
    result_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    finished_at = db.Column(db.DateTime, nullable=True)


class FeatureFlag(db.Model):
    __tablename__ = 'feature_flags'

    key = db.Column(db.String(80), primary_key=True)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    description = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)


class PlatformSetting(db.Model):
    __tablename__ = 'platform_settings'

    key = db.Column(db.String(80), primary_key=True)
    value_json = db.Column(db.JSON, nullable=True)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)


class NewsletterSubscriber(db.Model):
    __tablename__ = 'newsletter_subscribers'

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)


class CommunityPost(db.Model):
    __tablename__ = 'community_posts'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    topic = db.Column(db.String(60), nullable=False, default='career')
    is_mentorship_offer = db.Column(db.Boolean, nullable=False, default=False)
    is_hidden = db.Column(db.Boolean, nullable=False, default=False)
    report_count = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=get_utc_now, index=True)


class UserConnection(db.Model):
    __tablename__ = 'user_connections'

    id = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default='pending')  # pending | accepted | blocked
    created_at = db.Column(db.DateTime, default=get_utc_now)
