from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError


# Non-destructive column additions for legacy tables created in CareerLense v1
LEGACY_COLUMN_PATCHES = {
    'users': [
        ('role', "VARCHAR(30) NOT NULL DEFAULT 'user'"),
        ('username', 'VARCHAR(60)'),
        ('avatar_url', 'VARCHAR(500)'),
        ('email_verified', 'BOOLEAN NOT NULL DEFAULT 0'),
        ('totp_secret_enc', 'TEXT'),
        ('totp_enabled', 'BOOLEAN NOT NULL DEFAULT 0'),
        ('onboarding_completed', 'BOOLEAN NOT NULL DEFAULT 0'),
        ('onboarding_step', 'INTEGER NOT NULL DEFAULT 1'),
        ('plan_tier', "VARCHAR(30) NOT NULL DEFAULT 'free'"),
        ('ai_credits', 'INTEGER NOT NULL DEFAULT 25'),
        ('is_active', 'BOOLEAN NOT NULL DEFAULT 1'),
        ('last_login_at', 'DATETIME'),
        ('updated_at', 'DATETIME'),
    ],
    'resumes': [
        ('template', "VARCHAR(40) NOT NULL DEFAULT 'modern'"),
        ('section_order_json', 'JSON'),
        ('custom_sections_json', 'JSON'),
        ('style_settings_json', 'JSON'),
        ('is_primary', 'BOOLEAN NOT NULL DEFAULT 0'),
        ('share_slug', 'VARCHAR(80)'),
        ('is_public_shared', 'BOOLEAN NOT NULL DEFAULT 0'),
        ('source_format', 'VARCHAR(20)'),
        ('updated_at', 'DATETIME'),
    ],
    'resume_analyses': [
        ('grammar_issues', 'JSON'),
        ('readability_score', 'INTEGER'),
        ('report_json', 'JSON'),
    ],
    'job_matches': [
        ('user_id', 'INTEGER'),
        ('job_id', 'INTEGER'),
        ('eligibility_passed', 'BOOLEAN NOT NULL DEFAULT 1'),
        ('eligibility_issues', 'JSON'),
        ('feedback_rating', 'INTEGER'),
    ],
}


def run_migrations(app, db):
    """Idempotent schema migration runner that preserves existing rows."""
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    dialect = db.engine.dialect.name

    with db.engine.begin() as conn:
        for table_name, columns in LEGACY_COLUMN_PATCHES.items():
            if table_name not in existing_tables:
                continue
            current_cols = {col['name'] for col in inspector.get_columns(table_name)}
            for col_name, col_def in columns:
                if col_name not in current_cols:
                    pg_def = col_def
                    if dialect == 'postgresql':
                        pg_def = (
                            col_def.replace('DATETIME', 'TIMESTAMP')
                            .replace('BOOLEAN NOT NULL DEFAULT 0', 'BOOLEAN NOT NULL DEFAULT FALSE')
                            .replace('BOOLEAN NOT NULL DEFAULT 1', 'BOOLEAN NOT NULL DEFAULT TRUE')
                        )
                        conn.execute(text(f'ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col_name} {pg_def}'))
                    else:
                        conn.execute(text(f'ALTER TABLE {table_name} ADD COLUMN {col_name} {pg_def}'))

    db.create_all()
    _seed_defaults(app, db)


def _seed_defaults(app, db):
    from .models import FeatureFlag, PlatformSetting

    defaults = app.config.get('DEFAULT_FEATURE_FLAGS', {})
    changed = False
    for key, enabled in defaults.items():
        if not db.session.get(FeatureFlag, key):
            db.session.add(FeatureFlag(
                key=key,
                enabled=bool(enabled),
                description=f'Feature toggle for {key.replace("_", " ")}'
            ))
            changed = True

    if not db.session.get(PlatformSetting, 'pricing_plans'):
        db.session.add(PlatformSetting(
            key='pricing_plans',
            value_json={
                'free': {
                    'name': 'Free',
                    'price_inr': 0,
                    'billing': 'forever',
                    'ai_credits_monthly': 25,
                    'features': [
                        'Basic resume builder & 3 templates',
                        'Job discovery & basic matching',
                        'Limited AI resume scans',
                        'Application tracker',
                        '26 free public career tools',
                    ],
                },
                'pro': {
                    'name': 'Pro',
                    'price_inr': 199,
                    'billing': 'monthly',
                    'ai_credits_monthly': 250,
                    'features': [
                        'Advanced ATS & grammar analysis',
                        'Unlimited job-specific resume tailoring',
                        'Cover letter & outreach writer (EN/HI/Hinglish)',
                        '250 monthly AI credits',
                        'Smart Apply assistance & match insights',
                        'Text & coding interview preparation',
                    ],
                },
                'elite': {
                    'name': 'Elite',
                    'price_inr': 499,
                    'billing': 'monthly',
                    'ai_credits_monthly': 1000,
                    'features': [
                        '1,000 monthly AI credits',
                        'Authorized AI Autopilot workflows',
                        'Voice mock interviews & deep feedback',
                        'Advanced career analytics & salary tools',
                        'Personalized 30-to-365 day career roadmaps',
                    ],
                },
            }
        ))
        changed = True

    if not db.session.get(PlatformSetting, 'referral_rules'):
        db.session.add(PlatformSetting(
            key='referral_rules',
            value_json={
                'friends_required_for_bonus': 3,
                'bonus_credits': 30,
                'per_verified_referral_credits': 10,
                'enabled': True,
            }
        ))
        changed = True

    if changed:
        try:
            db.session.commit()
        except IntegrityError:
            # Safe under concurrent serverless cold-start seeding
            db.session.rollback()
