import os
from flask import Flask, jsonify, render_template, request, session
from .config import Config, database_url
from .models import db

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get('SQLALCHEMY_DATABASE_URI'):
        app.config['SQLALCHEMY_DATABASE_URI'] = database_url(
            app.config['ON_VERCEL'], app.config['VERCEL_ENV'], app.config['ALLOW_EPHEMERAL_PREVIEW']
        )
    if app.config['ON_VERCEL'] and not app.config['SECRET_KEY']:
        raise RuntimeError('Set a private SECRET_KEY before starting CareerLense on Vercel.')
    if app.config['ON_VERCEL'] and not 0 < app.config['MAX_UPLOAD_SIZE_MB'] <= 4:
        raise RuntimeError('Set MAX_UPLOAD_SIZE_MB to 4 or less on Vercel.')

    # Initialize database
    db.init_app(app)

    # Ensure uploads folder exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # Register blueprints
    from .routes import (
        main_bp, resume_bp, builder_bp, job_match_bp, ai_bp, export_bp, auth_bp
    )
    app.register_blueprint(main_bp)
    app.register_blueprint(resume_bp)
    app.register_blueprint(builder_bp)
    app.register_blueprint(job_match_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(auth_bp)

    # Context processors for global templates
    @app.context_processor
    def inject_global_data():
        return {
            'app_name': 'CareerLense',
            'tagline': 'See Your Career Clearly.',
            'secondary_tagline': 'Build. Analyze. Improve.',
            'no_login_badge': 'No Login Required',
            'canonical_base': 'https://careerlense.xyz',
            'og_image_url': 'https://careerlense.xyz/static/images/careerlense-og.png',
            'logo_path': '/static/images/careerlense-logo.png',
            'icon_path': '/static/images/careerlense-icon.png',
            'favicon_path': '/static/favicon.ico',
            'max_upload_size_mb': app.config['MAX_UPLOAD_SIZE_MB']
        }

    # Technical SEO: 301 redirect from Render host to canonical domain
    @app.before_request
    def redirect_render_domain():
        from flask import request, redirect
        host = request.host.split(':')[0].lower()
        if host == 'careerlense-wtv4.onrender.com':
            target_url = f"https://careerlense.xyz{request.full_path}"
            if target_url.endswith('?'):
                target_url = target_url[:-1]
            return redirect(target_url, code=301)

    @app.after_request
    def protect_private_responses(response):
        if request.path.startswith('/api/') or session.accessed or session.modified:
            response.headers['Cache-Control'] = 'private, no-store'
        return response

    # Custom Error Handlers (Never expose stack traces, user-friendly messages)
    @app.errorhandler(400)
    def bad_request(error):
        if app.debug:
            pass
        return jsonify({
            'error': 'Bad Request',
            'message': getattr(error, 'description', 'Invalid request data provided.')
        }), 400

    @app.errorhandler(404)
    def not_found(error):
        if getattr(error, 'description', None) and 'api' in str(error):
            return jsonify({'error': 'Resource not found.'}), 404
        return render_template('404.html'), 404

    @app.errorhandler(413)
    def request_entity_too_large(error):
        return jsonify({
            'error': 'File Too Large',
            'message': f'Uploaded file exceeds the maximum allowed size of {app.config["MAX_UPLOAD_SIZE_MB"]}MB. Please choose a smaller file.'
        }), 413

    @app.errorhandler(500)
    def internal_server_error(error):
        return jsonify({
            'error': 'Internal Server Error',
            'message': 'CareerLense encountered an unexpected error processing your request. Please try again.'
        }), 500

    # Create tables on startup
    with app.app_context():
        db.create_all()

    return app
