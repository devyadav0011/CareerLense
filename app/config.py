import os
from datetime import timedelta
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
root_dir = os.path.abspath(os.path.join(basedir, '..'))
load_dotenv(os.path.join(root_dir, '.env'))


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in ('1', 'true', 'yes', 'on')


class Config:
    """Application configuration with environment validation and defaults."""

    # Core Flask & Security
    FLASK_ENV = os.getenv('FLASK_ENV', 'development').lower()
    IS_VERCEL = bool(os.getenv('VERCEL') or os.getenv('VERCEL_ENV'))
    IS_PRODUCTION = FLASK_ENV == 'production' or os.getenv('VERCEL_ENV', '').lower() == 'production'
    SECRET_KEY = os.getenv('SECRET_KEY', 'careerlense-dev-only-change-in-production')
    TOKEN_ENCRYPTION_KEY = os.getenv('TOKEN_ENCRYPTION_KEY', '')
    APP_BASE_URL = os.getenv('APP_BASE_URL', 'https://careerlense.xyz').rstrip('/')

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', IS_PRODUCTION)
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    WTF_CSRF_ENABLED = _env_bool('WTF_CSRF_ENABLED', True)

    # Writable runtime directories (Vercel serverless allows writes only under /tmp)
    INSTANCE_FOLDER = '/tmp/careerlense/instance' if IS_VERCEL else None
    _DEFAULT_SQLITE_DIR = INSTANCE_FOLDER if IS_VERCEL else os.path.join(root_dir, 'instance')

    # Database (SQLite default locally, PostgreSQL + pgvector supported via DATABASE_URL)
    _RAW_DB_URL = (
        os.getenv('DATABASE_URL')
        or os.getenv('DATABASE_POSTGRES_URL')
        or os.getenv('DATABASE_URL_POOLED')
        or ''
    ).strip()
    if IS_VERCEL and (
        not _RAW_DB_URL
        or (_RAW_DB_URL.startswith('sqlite:///') and not _RAW_DB_URL.startswith('sqlite:////tmp'))
    ):
        _RAW_DB_URL = ''
    SQLALCHEMY_DATABASE_URI = _RAW_DB_URL or f'sqlite:///{os.path.join(_DEFAULT_SQLITE_DIR, "career_lense.db")}'
    if SQLALCHEMY_DATABASE_URI.startswith('postgres://'):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace('postgres://', 'postgresql://', 1)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
    }

    # Uploads
    MAX_UPLOAD_SIZE_MB = int(os.getenv('MAX_UPLOAD_SIZE_MB', 10))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    UPLOAD_FOLDER = '/tmp/careerlense/uploads' if IS_VERCEL else os.path.join(root_dir, 'uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg'}
    SESSION_TTL_SECONDS = int(os.getenv('SESSION_TTL_SECONDS', 86400))

    # AI Configuration
    AI_PROVIDER = os.getenv('AI_PROVIDER', 'gemini').lower()
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    AI_DAILY_TOKEN_BUDGET = int(os.getenv('AI_DAILY_TOKEN_BUDGET', 250000))
    AI_REQUEST_TIMEOUT = int(os.getenv('AI_REQUEST_TIMEOUT', 25))

    # OAuth & External Integrations
    GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')
    GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET', '')
    GITHUB_CLIENT_ID = os.getenv('GITHUB_CLIENT_ID', '')
    GITHUB_CLIENT_SECRET = os.getenv('GITHUB_CLIENT_SECRET', '')
    GMAIL_CLIENT_ID = os.getenv('GMAIL_CLIENT_ID', '') or GOOGLE_CLIENT_ID
    GMAIL_CLIENT_SECRET = os.getenv('GMAIL_CLIENT_SECRET', '') or GOOGLE_CLIENT_SECRET

    # NIMBLUX
    NIMBLUX_API_URL = os.getenv('NIMBLUX_API_URL', 'https://www.nimblux.xyz').rstrip('/')
    NIMBLUX_API_KEY = os.getenv('NIMBLUX_API_KEY', '')

    # Payments (Razorpay)
    RAZORPAY_KEY_ID = os.getenv('RAZORPAY_KEY_ID', '')
    RAZORPAY_KEY_SECRET = os.getenv('RAZORPAY_KEY_SECRET', '')
    RAZORPAY_WEBHOOK_SECRET = os.getenv('RAZORPAY_WEBHOOK_SECRET', '')

    # Email / SMTP
    SMTP_HOST = os.getenv('SMTP_HOST', '')
    SMTP_PORT = int(os.getenv('SMTP_PORT', 587))
    SMTP_USER = os.getenv('SMTP_USER', '')
    SMTP_PASSWORD = os.getenv('SMTP_PASSWORD', '')
    EMAIL_FROM = os.getenv('EMAIL_FROM', 'noreply@careerlense.xyz')

    # Redis / Worker
    REDIS_URL = os.getenv('REDIS_URL', '')

    # Analytics & SEO
    POSTHOG_KEY = os.getenv('POSTHOG_KEY', '')
    POSTHOG_HOST = os.getenv('POSTHOG_HOST', 'https://app.posthog.com')
    GA_MEASUREMENT_ID = os.getenv('GA_MEASUREMENT_ID', '')
    SENTRY_DSN = os.getenv('SENTRY_DSN', '')
    GOOGLE_SITE_VERIFICATION = os.getenv('GOOGLE_SITE_VERIFICATION', '')
    BING_SITE_VERIFICATION = os.getenv('BING_SITE_VERIFICATION', '')
    ADSENSE_CLIENT = os.getenv('ADSENSE_CLIENT', '')

    # Transparent Resume Scoring Weights (Sum to 1.0)
    SCORE_WEIGHTS = {
        'content': 0.20,
        'skills': 0.15,
        'projects': 0.15,
        'experience': 0.15,
        'education': 0.10,
        'formatting': 0.10,
        'completeness': 0.15
    }

    # Legacy Job Match Weights (Sum to 1.0)
    JOB_MATCH_WEIGHTS = {
        'skills': 0.35,
        'experience': 0.25,
        'projects': 0.20,
        'keywords': 0.10,
        'education': 0.10
    }

    # CareerLense 2.0 7-Component Configurable Job Matching Weights (Sum to 1.0)
    JOB_MATCH_V2_WEIGHTS = {
        'skills': 0.35,
        'experience': 0.20,
        'role_preference': 0.15,
        'education': 0.10,
        'location': 0.10,
        'compensation': 0.05,
        'availability': 0.05
    }

    # Default Feature Flags
    DEFAULT_FEATURE_FLAGS = {
        'ai_agent': True,
        'job_discovery': True,
        'auto_apply': True,
        'autopilot': True,
        'gmail_oauth': True,
        'github_oauth': True,
        'nimblux_integration': True,
        'interview_coach': True,
        'career_academy': True,
        'employer_portal': True,
        'college_portal': True,
        'payments': True,
        'community': True,
        'pwa': True,
        'adsense': False,
    }

    @classmethod
    def get_runtime(cls, key: str, default: str = '') -> str:
        """Read latest environment override before falling back to class attribute."""
        return os.getenv(key, getattr(cls, key, default))

    @classmethod
    def validate(cls) -> list[str]:
        """Return configuration warnings (non-fatal) for health/startup diagnostics."""
        warnings: list[str] = []
        if cls.IS_PRODUCTION and (
            not cls.SECRET_KEY or 'dev-only' in cls.SECRET_KEY or 'change-in-production' in cls.SECRET_KEY
        ):
            warnings.append('SECRET_KEY is using an insecure default in production.')
        if cls.IS_VERCEL and not cls._RAW_DB_URL:
            warnings.append('Vercel ephemeral /tmp SQLite active; configure DATABASE_URL for persistent storage.')
        if not cls.GEMINI_API_KEY and not cls.OPENAI_API_KEY:
            warnings.append('No external AI provider API key set; running with deterministic HeuristicFallbackProvider.')
        if not cls.RAZORPAY_KEY_ID or not cls.RAZORPAY_KEY_SECRET:
            warnings.append('Razorpay credentials not set; payments run in local sandbox verification mode.')
        return warnings
