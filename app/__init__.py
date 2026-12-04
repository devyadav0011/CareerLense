import hashlib
import os
from datetime import datetime, timezone
from flask import Flask, jsonify, redirect, render_template, request, session

from .config import Config
from .migrations import run_migrations
from .models import AuthToken, FeatureFlag, User, db
from .utils.security import get_csrf_token, verify_csrf_token


def create_app(config_class=Config):
    instance_dir = getattr(config_class, 'INSTANCE_FOLDER', None)
    app = Flask(__name__, instance_path=instance_dir) if instance_dir else Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    db.init_app(app)

    # Register all modular blueprints
    from .routes import (
        academy_bp,
        admin_bp,
        ai_bp,
        applications_bp,
        auth_bp,
        autopilot_bp,
        billing_bp,
        builder_bp,
        export_bp,
        health_bp,
        integrations_bp,
        job_match_bp,
        jobs_bp,
        main_bp,
        portals_bp,
        portfolio_bp,
        profile_bp,
        resume_bp,
        tools_bp,
    )

    for bp in (
        main_bp, resume_bp, builder_bp, job_match_bp, ai_bp, export_bp,
        auth_bp, profile_bp, jobs_bp, applications_bp, autopilot_bp,
        tools_bp, academy_bp, portfolio_bp, integrations_bp, billing_bp,
        portals_bp, admin_bp, health_bp,
    ):
        app.register_blueprint(bp)

    @app.context_processor
    def inject_global_data():
        flags = {}
        try:
            flags = {f.key: f.enabled for f in FeatureFlag.query.all()}
        except Exception:
            flags = dict(app.config.get('DEFAULT_FEATURE_FLAGS', {}))
        return {
            'app_name': 'CareerLense',
            'product_name': 'CareerLense AI',
            'tagline': 'Your Next Career. On Autopilot.',
            'secondary_tagline': 'Learn. Build. Apply. Get Hired.',
            'no_login_badge': 'Free Core Tools',
            'canonical_base': app.config.get('APP_BASE_URL', 'https://careerlense.xyz'),
            'og_image_url': 'https://careerlense.xyz/static/images/careerlense-og.png',
            'logo_path': '/static/images/careerlense-logo.png',
            'icon_path': '/static/images/careerlense-icon.png',
            'favicon_path': '/static/favicon.ico',
            'csrf_token': get_csrf_token,
            'feature_flags': flags,
            'adsense_client': app.config.get('ADSENSE_CLIENT', ''),
            'ga_measurement_id': app.config.get('GA_MEASUREMENT_ID', ''),
            'posthog_key': app.config.get('POSTHOG_KEY', ''),
            'posthog_host': app.config.get('POSTHOG_HOST', 'https://app.posthog.com'),
            'google_site_verification': app.config.get('GOOGLE_SITE_VERIFICATION', ''),
            'bing_site_verification': app.config.get('BING_SITE_VERIFICATION', ''),
        }

    @app.before_request
    def enforce_domain_and_csrf():
        # 301 redirect from Render host to canonical domain
        host = request.host.split(':')[0].lower()
        if host == 'careerlense-wtv4.onrender.com':
            target_url = f'https://careerlense.xyz{request.full_path}'
            if target_url.endswith('?'):
                target_url = target_url[:-1]
            return redirect(target_url, code=301)

        # Chrome extension bearer-token authentication (explicit header, not ambient cookies)
        auth_hdr = request.headers.get('Authorization', '')
        if auth_hdr.startswith('Bearer clx_'):
            raw_tok = auth_hdr[7:].strip()
            tok_hash = hashlib.sha256(raw_tok.encode('utf-8')).hexdigest()
            tok = AuthToken.query.filter_by(purpose='extension_token', token_hash=tok_hash).first()
            if not tok:
                return jsonify({'error': 'Invalid extension pairing token.'}), 401
            exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc):
                return jsonify({'error': 'Extension pairing token expired.'}), 401
            user = db.session.get(User, tok.user_id)
            if not user or not user.is_active:
                return jsonify({'error': 'Extension user account is unavailable.'}), 401
            session['user_id'] = user.id
            session['user_role'] = user.role or 'user'
            return None

        # CSRF check on mutating requests when enabled (exempt webhooks)
        if app.config.get('WTF_CSRF_ENABLED', True) and request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            if request.path.startswith('/api/webhooks/'):
                return None
            submitted = request.headers.get('X-CSRF-Token') or request.form.get('_csrf_token')
            if not verify_csrf_token(submitted):
                return jsonify({'error': 'CSRF verification failed. Refresh the page and retry.'}), 403
        return None

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault('Permissions-Policy', 'geolocation=(), payment=(self)')
        if app.config.get('IS_PRODUCTION'):
            response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        return response

    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({
            'error': 'Bad Request',
            'message': getattr(error, 'description', 'Invalid request data provided.')
        }), 400

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Resource not found.'}), 404
        return render_template('404.html'), 404

    @app.errorhandler(413)
    def request_entity_too_large(error):
        return jsonify({
            'error': 'File Too Large',
            'message': f'Uploaded file exceeds {app.config["MAX_UPLOAD_SIZE_MB"]}MB limit.'
        }), 413

    @app.errorhandler(500)
    def internal_server_error(error):
        return jsonify({
            'error': 'Internal Server Error',
            'message': 'CareerLense encountered an unexpected error processing your request.'
        }), 500

    with app.app_context():
        run_migrations(app, db)

    return app
