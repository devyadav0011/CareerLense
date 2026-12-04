from .academy import academy_bp
from .admin import admin_bp
from .ai import ai_bp
from .applications import applications_bp
from .auth import auth_bp
from .autopilot import autopilot_bp
from .billing import billing_bp
from .builder import builder_bp
from .export import export_bp
from .health import health_bp
from .integrations import integrations_bp
from .job_match import job_match_bp
from .jobs import jobs_bp
from .main import main_bp
from .portals import portals_bp
from .portfolio import portfolio_bp
from .profile import profile_bp
from .resume import resume_bp
from .tools import tools_bp

__all__ = [
    'main_bp', 'resume_bp', 'builder_bp', 'job_match_bp', 'ai_bp', 'export_bp',
    'auth_bp', 'profile_bp', 'jobs_bp', 'applications_bp', 'autopilot_bp',
    'tools_bp', 'academy_bp', 'portfolio_bp', 'integrations_bp', 'billing_bp',
    'portals_bp', 'admin_bp', 'health_bp',
]
