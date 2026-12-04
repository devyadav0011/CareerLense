import os
import tempfile
from pathlib import Path

from sqlalchemy.engine import make_url
from dotenv import load_dotenv

# Load environment variables
basedir = os.path.abspath(os.path.dirname(__file__))
root_dir = os.path.abspath(os.path.join(basedir, '..'))
load_dotenv(os.path.join(root_dir, '.env'))

def database_url(on_vercel, vercel_env, allow_ephemeral_preview):
    configured = os.getenv('DATABASE_URL')
    if configured:
        url = make_url(configured)
        if url.drivername in {'postgres', 'postgresql'}:
            url = url.set(drivername='postgresql+psycopg')
        if on_vercel and url.drivername != 'postgresql+psycopg':
            raise RuntimeError('Vercel requires a persistent PostgreSQL DATABASE_URL.')
        return url
    if on_vercel:
        if vercel_env != 'preview' or not allow_ephemeral_preview:
            raise RuntimeError('Set DATABASE_URL before starting CareerLense on Vercel.')
        # Synthetic smoke tests only. Never use this database for real accounts.
        preview_db = Path(tempfile.gettempdir()) / 'careerlense-preview.sqlite'
        return f'sqlite:///{preview_db}'
    return f'sqlite:///{os.path.join(root_dir, "career_lense.db")}'


class Config:
    ON_VERCEL = os.getenv('VERCEL') == '1'
    VERCEL_ENV = os.getenv('VERCEL_ENV')
    ALLOW_EPHEMERAL_PREVIEW = os.getenv('ALLOW_EPHEMERAL_PREVIEW') == '1'
    SECRET_KEY = os.getenv('SECRET_KEY') or (None if ON_VERCEL else 'careerlense-secret-key-production-ready')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True} if ON_VERCEL else {}
    USE_DATABASE_SESSIONS = ON_VERCEL
    SESSION_COOKIE_SECURE = ON_VERCEL
    SESSION_COOKIE_SAMESITE = 'Lax' if ON_VERCEL else None

    # Limit Vercel requests to 4 MiB to leave space for multipart headers
    # below the standard 4.5 MB function payload limit.
    MAX_UPLOAD_SIZE_MB = int(os.getenv('MAX_UPLOAD_SIZE_MB', 4 if ON_VERCEL else 10))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    UPLOAD_FOLDER = (os.path.join(tempfile.gettempdir(), 'careerlense-uploads')
                     if ON_VERCEL else os.path.join(root_dir, 'uploads'))
    ALLOWED_EXTENSIONS = {'pdf', 'docx'}

    # AI Configuration
    AI_PROVIDER = os.getenv('AI_PROVIDER', 'gemini').lower()
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')

    # Transparent Scoring Algorithm Weights (Sum to 1.0)
    SCORE_WEIGHTS = {
        'content': 0.20,
        'skills': 0.15,
        'projects': 0.15,
        'experience': 0.15,
        'education': 0.10,
        'formatting': 0.10,
        'completeness': 0.15
    }

    # Job Match Weights (Sum to 1.0)
    JOB_MATCH_WEIGHTS = {
        'skills': 0.35,
        'experience': 0.25,
        'projects': 0.20,
        'keywords': 0.10,
        'education': 0.10
    }
