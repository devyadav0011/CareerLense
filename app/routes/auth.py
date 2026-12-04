import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests
from flask import Blueprint, current_app, jsonify, redirect, request, session, url_for

from ..config import Config
from ..models import (
    AuditLog,
    AuthToken,
    AutopilotSetting,
    CreditTransaction,
    OAuthAccount,
    Referral,
    Resume,
    ResumeAnalysis,
    User,
    UserPreference,
    UserProfile,
    db,
)
from ..services.notification_service import NotificationService
from ..utils.security import (
    decrypt_secret,
    encrypt_secret,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    rate_limit,
    validate_email,
    verify_password,
    verify_totp,
)
from ..utils.session_store import SessionStore

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _establish_user_session(user: User) -> None:
    session['user_id'] = user.id
    session['user_name'] = user.name
    session['user_email'] = user.email
    session['user_role'] = user.role or 'user'
    session.permanent = True
    session.modified = True
    user.last_login_at = datetime.now(timezone.utc)
    if not UserProfile.query.filter_by(user_id=user.id).first():
        db.session.add(UserProfile(user_id=user.id, full_name=user.name))
    if not UserPreference.query.filter_by(user_id=user.id).first():
        db.session.add(UserPreference(user_id=user.id))
    if not AutopilotSetting.query.filter_by(user_id=user.id).first():
        db.session.add(AutopilotSetting(user_id=user.id))
    db.session.commit()


@auth_bp.route('/register', methods=['POST'])
@rate_limit(limit=20, window_seconds=300, scope='auth_register')
def register():
    data = request.get_json(silent=True) or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    referral_code = (data.get('referral_code') or '').strip()

    if not name or not email or not password:
        return jsonify({'error': 'Name, email, and password are required.'}), 400
    if not validate_email(email):
        return jsonify({'error': 'Please provide a valid email address.'}), 400
    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters long.'}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'An account with this email already exists.'}), 409

    try:
        username_base = ''.join(ch for ch in email.split('@')[0].lower() if ch.isalnum() or ch in ('-', '_'))[:30] or 'user'
        username = f'{username_base}-{secrets.token_hex(2)}'
        user = User(
            name=name,
            email=email,
            username=username,
            password_hash=hash_password(password),
            role='user',
            ai_credits=25,
        )
        db.session.add(user)
        db.session.flush()

        # Optional referral attribution (prevent self-referral)
        if referral_code:
            ref_owner = User.query.filter_by(username=referral_code).first()
            if ref_owner and ref_owner.id != user.id:
                ip_hash = hashlib.sha256((request.remote_addr or '').encode('utf-8')).hexdigest()
                db.session.add(Referral(
                    referrer_user_id=ref_owner.id,
                    referred_user_id=user.id,
                    code=referral_code,
                    status='pending',
                    ip_hash=ip_hash,
                ))

        # Issue initial email OTP verification token
        otp_code = f'{secrets.randbelow(900000) + 100000}'
        db.session.add(AuthToken(
            user_id=user.id,
            purpose='email_otp',
            token_hash=_hash_token(otp_code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        ))
        db.session.add(AuditLog(actor_user_id=user.id, action='user_registered', resource_type='user', resource_id=str(user.id)))
        db.session.commit()

        _establish_user_session(user)
        NotificationService.send_smtp_email(
            email,
            'Verify your CareerLense account',
            f'Hi {name},\n\nYour CareerLense email verification code is: {otp_code} (expires in 15 minutes).\n',
        )

        return jsonify({
            'success': True,
            'user': user.to_dict(),
            'message': 'Account created successfully!'
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Registration failed: {str(e)}'}), 500


@auth_bp.route('/login', methods=['POST'])
@rate_limit(limit=30, window_seconds=300, scope='auth_login')
def login():
    data = request.get_json(silent=True) or {}
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    totp_code = (data.get('totp_code') or '').strip()

    if not email or not password:
        return jsonify({'error': 'Email and password are required.'}), 400

    user = User.query.filter_by(email=email).first()
    if not user or not verify_password(user.password_hash, password):
        return jsonify({'error': 'Invalid email or password.'}), 401
    if not user.is_active:
        return jsonify({'error': 'This account has been deactivated. Contact support.'}), 403

    if user.totp_enabled:
        if not totp_code:
            return jsonify({'error': 'Two-factor authentication code required.', 'requires_2fa': True}), 403
        secret = decrypt_secret(user.totp_secret_enc)
        if not secret or not verify_totp(secret, totp_code):
            return jsonify({'error': 'Invalid 2FA verification code.', 'requires_2fa': True}), 401

    _establish_user_session(user)
    db.session.add(AuditLog(actor_user_id=user.id, action='user_login', resource_type='user', resource_id=str(user.id)))
    db.session.commit()

    return jsonify({
        'success': True,
        'user': user.to_dict(),
        'message': f'Welcome back, {user.name}!'
    })


@auth_bp.route('/logout', methods=['POST'])
def logout():
    for key in ('user_id', 'user_name', 'user_email', 'user_role'):
        session.pop(key, None)
    session.modified = True
    return jsonify({'success': True, 'message': 'Logged out successfully.'})


@auth_bp.route('/me', methods=['GET'])
def get_me():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'user': None, 'authenticated': False})

    user = db.session.get(User, user_id)
    if not user:
        session.pop('user_id', None)
        return jsonify({'user': None, 'authenticated': False})

    return jsonify({'user': user.to_dict(), 'authenticated': True})


# --- Email OTP Verification ---

@auth_bp.route('/otp/request', methods=['POST'])
@rate_limit(limit=10, window_seconds=300, scope='auth_otp')
def request_email_otp():
    user_id = session.get('user_id')
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    user = db.session.get(User, user_id) if user_id else User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'error': 'Account not found.'}), 404

    otp = f'{secrets.randbelow(900000) + 100000}'
    db.session.add(AuthToken(
        user_id=user.id,
        purpose='email_otp',
        token_hash=_hash_token(otp),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    ))
    db.session.commit()
    sent = NotificationService.send_smtp_email(
        user.email,
        'CareerLense Verification Code',
        f'Your CareerLense verification code is {otp}. It expires in 15 minutes.',
    )
    resp = {'success': True, 'email_sent': sent, 'message': 'Verification code generated.'}
    if current_app.config.get('TESTING'):
        resp['test_otp'] = otp
    return jsonify(resp)


@auth_bp.route('/otp/verify', methods=['POST'])
def verify_email_otp():
    data = request.get_json(silent=True) or {}
    otp = (data.get('otp') or '').strip()
    user_id = session.get('user_id')
    email = (data.get('email') or '').strip().lower()
    user = db.session.get(User, user_id) if user_id else User.query.filter_by(email=email).first()
    if not user or not otp:
        return jsonify({'error': 'User and OTP code are required.'}), 400

    now = datetime.now(timezone.utc)
    tok = (
        AuthToken.query.filter_by(user_id=user.id, purpose='email_otp', token_hash=_hash_token(otp), used_at=None)
        .order_by(AuthToken.created_at.desc())
        .first()
    )
    if not tok:
        return jsonify({'error': 'Invalid verification code.'}), 400
    exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        return jsonify({'error': 'Verification code has expired.'}), 400

    tok.used_at = now
    user.email_verified = True
    # Reward verified referral if applicable
    ref = Referral.query.filter_by(referred_user_id=user.id, status='pending').first()
    if ref:
        ref.status = 'verified'
        verified_count = Referral.query.filter_by(referrer_user_id=ref.referrer_user_id, status='verified').count()
        referrer = db.session.get(User, ref.referrer_user_id)
        if referrer:
            credits = 10
            if verified_count % 3 == 0:
                credits += 30
            referrer.ai_credits = (referrer.ai_credits or 0) + credits
            ref.reward_credits = credits
            ref.status = 'rewarded'
            db.session.add(CreditTransaction(
                user_id=referrer.id,
                delta=credits,
                balance_after=referrer.ai_credits,
                reason=f'Verified referral reward ({user.email})',
                reference_id=f'ref_{ref.id}',
            ))

    db.session.commit()
    return jsonify({'success': True, 'email_verified': True, 'message': 'Email verified successfully!'})


# --- Password Reset ---

@auth_bp.route('/password-reset/request', methods=['POST'])
@rate_limit(limit=10, window_seconds=300, scope='auth_pw_reset')
def request_password_reset():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    user = User.query.filter_by(email=email).first()
    resp = {'success': True, 'message': 'If an account matches this email, reset instructions have been sent.'}
    if user:
        raw_token = secrets.token_urlsafe(24)
        db.session.add(AuthToken(
            user_id=user.id,
            purpose='password_reset',
            token_hash=_hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        db.session.commit()
        reset_link = f"{Config.get_runtime('APP_BASE_URL', 'https://careerlense.xyz')}/login?reset_token={raw_token}"
        NotificationService.send_smtp_email(
            user.email,
            'CareerLense Password Reset',
            f'Use this token/link within 1 hour to reset your password:\n{reset_link}\nToken: {raw_token}',
        )
        if current_app.config.get('TESTING'):
            resp['test_reset_token'] = raw_token
    return jsonify(resp)


@auth_bp.route('/password-reset/confirm', methods=['POST'])
def confirm_password_reset():
    data = request.get_json(silent=True) or {}
    token = (data.get('token') or '').strip()
    new_password = data.get('new_password') or ''
    if not token or len(new_password) < 6:
        return jsonify({'error': 'Valid reset token and new password (min 6 chars) are required.'}), 400

    now = datetime.now(timezone.utc)
    tok = AuthToken.query.filter_by(purpose='password_reset', token_hash=_hash_token(token), used_at=None).first()
    if not tok:
        return jsonify({'error': 'Invalid or expired reset token.'}), 400
    exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        return jsonify({'error': 'Reset token expired.'}), 400

    user = db.session.get(User, tok.user_id)
    if not user:
        return jsonify({'error': 'Account not found.'}), 404
    user.password_hash = hash_password(new_password)
    tok.used_at = now
    db.session.commit()
    return jsonify({'success': True, 'message': 'Password updated successfully.'})


# --- Optional Two-Factor Authentication (TOTP) ---

@auth_bp.route('/2fa/setup', methods=['POST'])
def setup_2fa():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    secret = generate_totp_secret()
    user.totp_secret_enc = encrypt_secret(secret)
    db.session.commit()
    return jsonify({
        'success': True,
        'secret': secret,
        'otpauth_uri': get_totp_uri(secret, user.email),
    })


@auth_bp.route('/2fa/verify', methods=['POST'])
def enable_2fa():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    user = db.session.get(User, uid)
    secret = decrypt_secret(user.totp_secret_enc)
    if not secret or not verify_totp(secret, code):
        return jsonify({'error': 'Invalid TOTP verification code.'}), 400
    user.totp_enabled = True
    db.session.commit()
    return jsonify({'success': True, 'totp_enabled': True, 'message': 'Two-factor authentication enabled.'})


@auth_bp.route('/2fa/disable', methods=['POST'])
def disable_2fa():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    user.totp_enabled = False
    user.totp_secret_enc = None
    db.session.commit()
    return jsonify({'success': True, 'totp_enabled': False, 'message': 'Two-factor authentication disabled.'})


# --- Google & GitHub OAuth Sign-In ---

@auth_bp.route('/oauth/<provider>/start', methods=['GET'])
def oauth_start(provider: str):
    provider = provider.lower()
    if provider not in ('google', 'github'):
        return jsonify({'error': 'Unsupported OAuth provider.'}), 400
    state = secrets.token_urlsafe(24)
    session[f'oauth_state_{provider}'] = state
    callback = url_for('auth.oauth_callback', provider=provider, _external=True)

    if provider == 'google':
        cid = str(Config.get_runtime('GOOGLE_CLIENT_ID', '')).strip()
        if not cid:
            return jsonify({'configured': False, 'error': 'Google Sign-In requires GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.'}), 503
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
            'client_id': cid, 'redirect_uri': callback, 'response_type': 'code',
            'scope': 'openid email profile', 'state': state,
        })
        return redirect(url)

    cid = str(Config.get_runtime('GITHUB_CLIENT_ID', '')).strip()
    if not cid:
        return jsonify({'configured': False, 'error': 'GitHub Sign-In requires GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET.'}), 503
    url = 'https://github.com/login/oauth/authorize?' + urlencode({
        'client_id': cid, 'redirect_uri': callback, 'scope': 'read:user user:email', 'state': state,
    })
    return redirect(url)


@auth_bp.route('/oauth/<provider>/callback', methods=['GET'])
def oauth_callback(provider: str):
    provider = provider.lower()
    code = request.args.get('code')
    state = request.args.get('state')
    expected_state = session.pop(f'oauth_state_{provider}', None)
    if not code or not state or state != expected_state:
        return jsonify({'error': 'Invalid or expired OAuth state.'}), 400

    callback = url_for('auth.oauth_callback', provider=provider, _external=True)
    if provider == 'google':
        resp = requests.post('https://oauth2.googleapis.com/token', data={
            'code': code,
            'client_id': Config.get_runtime('GOOGLE_CLIENT_ID', ''),
            'client_secret': Config.get_runtime('GOOGLE_CLIENT_SECRET', ''),
            'redirect_uri': callback,
            'grant_type': 'authorization_code',
        }, timeout=15)
        resp.raise_for_status()
        tokens = resp.json()
        uinfo = requests.get('https://www.googleapis.com/oauth2/v3/userinfo', headers={'Authorization': f"Bearer {tokens['access_token']}"}, timeout=10).json()
        puid, email, name = uinfo.get('sub'), (uinfo.get('email') or '').lower(), uinfo.get('name') or 'CareerLense User'
    else:
        resp = requests.post('https://github.com/login/oauth/access_token', headers={'Accept': 'application/json'}, data={
            'client_id': Config.get_runtime('GITHUB_CLIENT_ID', ''),
            'client_secret': Config.get_runtime('GITHUB_CLIENT_SECRET', ''),
            'code': code,
            'redirect_uri': callback,
        }, timeout=15)
        resp.raise_for_status()
        tokens = resp.json()
        hdr = {'Authorization': f"Bearer {tokens['access_token']}", 'Accept': 'application/vnd.github+json'}
        uinfo = requests.get('https://api.github.com/user', headers=hdr, timeout=10).json()
        emails = requests.get('https://api.github.com/user/emails', headers=hdr, timeout=10).json()
        primary = next((e['email'] for e in emails if e.get('primary')), None) or uinfo.get('email') or f"{uinfo.get('login')}@users.noreply.github.com"
        puid, email, name = str(uinfo.get('id')), primary.lower(), uinfo.get('name') or uinfo.get('login') or 'GitHub User'

    oauth = OAuthAccount.query.filter_by(provider=provider, provider_user_id=str(puid)).first()
    if oauth:
        user = db.session.get(User, oauth.user_id)
        oauth.access_token_enc = encrypt_secret(tokens.get('access_token'))
    else:
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(
                name=name,
                email=email,
                username=f"{email.split('@')[0][:24]}-{secrets.token_hex(2)}",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                email_verified=True,
            )
            db.session.add(user)
            db.session.flush()
        oauth = OAuthAccount(
            user_id=user.id,
            provider=provider,
            provider_user_id=str(puid),
            provider_email=email,
            access_token_enc=encrypt_secret(tokens.get('access_token')),
        )
        db.session.add(oauth)
    db.session.commit()
    _establish_user_session(user)
    return redirect('/dashboard')


# --- Extension Token ---

@auth_bp.route('/extension-token', methods=['POST'])
def issue_extension_token():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Sign in first to pair the CareerLense Chrome extension.'}), 401
    raw = f'clx_{secrets.token_urlsafe(32)}'
    db.session.add(AuthToken(
        user_id=uid,
        purpose='extension_token',
        token_hash=_hash_token(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    ))
    db.session.commit()
    return jsonify({'success': True, 'token': raw, 'expires_in_days': 30})


# --- 8-Step Intelligent Onboarding ---

@auth_bp.route('/onboarding', methods=['GET', 'POST'])
def onboarding():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    profile = UserProfile.query.filter_by(user_id=uid).first() or UserProfile(user_id=uid, full_name=user.name)
    prefs = UserPreference.query.filter_by(user_id=uid).first() or UserPreference(user_id=uid)
    db.session.add(profile)
    db.session.add(prefs)

    if request.method == 'GET':
        db.session.commit()
        return jsonify({
            'step': user.onboarding_step,
            'completed': bool(user.onboarding_completed),
            'profile': profile.to_dict(),
            'preferences': prefs.to_dict(),
        })

    data = request.get_json(silent=True) or {}
    step = int(data.get('step', user.onboarding_step or 1))
    user.onboarding_step = max(1, min(8, step))

    if 'confirmed_data' in data:
        profile.confirmed_json = data['confirmed_data']
        pi = (data['confirmed_data'] or {}).get('personal_info', {})
        profile.full_name = pi.get('full_name') or profile.full_name
        profile.headline = pi.get('title') or profile.headline
        profile.phone = pi.get('phone') or profile.phone
        profile.location = pi.get('location') or profile.location
        profile.summary = pi.get('summary') or profile.summary
    if 'target_roles' in data:
        prefs.target_roles_json = data['target_roles']
    if 'preferred_locations' in data:
        prefs.preferred_locations_json = data['preferred_locations']
    if 'remote_preference' in data:
        prefs.remote_preference = data['remote_preference']
    if 'employment_types' in data:
        prefs.employment_types_json = data['employment_types']
    if 'expected_salary_min' in data:
        profile.expected_salary_min = data['expected_salary_min']
    if 'expected_salary_max' in data:
        profile.expected_salary_max = data['expected_salary_max']
    if 'salary_currency' in data:
        profile.salary_currency = data['salary_currency']
    if data.get('complete') or data.get('skip_remaining'):
        user.onboarding_completed = True
        user.onboarding_step = 8

    db.session.commit()
    return jsonify({
        'success': True,
        'step': user.onboarding_step,
        'completed': bool(user.onboarding_completed),
        'profile': profile.to_dict(),
        'preferences': prefs.to_dict(),
    })


# --- Saved Resumes (Preserved + Load-to-session) ---

@auth_bp.route('/save-resume', methods=['POST'])
def save_resume_to_account():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Please log in to permanently save your resume to your account.'}), 401

    curr = SessionStore.get_current_resume()
    if not curr:
        return jsonify({'error': 'No active resume found in session to save.'}), 400

    data = request.get_json(silent=True) or {}
    title = data.get('title') or curr.get('structured_data', {}).get('personal_info', {}).get('full_name') or 'My Resume'

    try:
        new_resume = Resume(
            user_id=user_id,
            title=title,
            filename=curr.get('filename'),
            raw_text=curr.get('raw_text'),
            structured_data=curr.get('structured_data'),
            template=curr.get('template', 'modern'),
        )
        db.session.add(new_resume)
        db.session.commit()
        SessionStore.update_current_resume(resume_id=new_resume.id)

        scores = curr.get('scores', {})
        if scores:
            sec_scores = scores.get('section_scores', {})
            analysis = ResumeAnalysis(
                resume_id=new_resume.id,
                overall_score=scores.get('overall_score', 0),
                content_score=sec_scores.get('content', 0),
                skills_score=sec_scores.get('skills', 0),
                projects_score=sec_scores.get('projects', 0),
                experience_score=sec_scores.get('experience', 0),
                education_score=sec_scores.get('education', 0),
                formatting_score=sec_scores.get('formatting', 0),
                completeness_score=sec_scores.get('completeness', 0),
                ats_style_score=curr.get('ats', {}).get('ats_score', 0),
                score_breakdown=sec_scores,
                strengths=scores.get('strengths', []),
                weaknesses=scores.get('weaknesses', []),
                missing_items=scores.get('missing_items', []),
            )
            db.session.add(analysis)
            db.session.commit()

        return jsonify({
            'success': True,
            'resume': new_resume.to_dict(),
            'message': 'Resume saved to your account successfully!'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to save resume: {str(e)}'}), 500


@auth_bp.route('/saved-resumes', methods=['GET'])
def get_saved_resumes():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Authentication required.'}), 401

    resumes = Resume.query.filter_by(user_id=user_id).order_by(Resume.created_at.desc()).all()
    results = []
    for r in resumes:
        latest_analysis = ResumeAnalysis.query.filter_by(resume_id=r.id).order_by(ResumeAnalysis.created_at.desc()).first()
        res_data = r.to_dict()
        res_data['latest_analysis'] = latest_analysis.to_dict() if latest_analysis else None
        results.append(res_data)
    return jsonify({'resumes': results})


@auth_bp.route('/saved-resumes/<int:resume_id>/load', methods=['POST'])
def load_saved_resume(resume_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Authentication required.'}), 401
    resume = Resume.query.filter_by(id=resume_id, user_id=user_id).first()
    if not resume:
        return jsonify({'error': 'Resume not found.'}), 404
    SessionStore.set_current_resume({
        'resume_id': resume.id,
        'filename': resume.filename or f'{resume.title}.pdf',
        'raw_text': resume.raw_text or '',
        'structured_data': resume.structured_data or {},
        'template': resume.template or 'modern',
    })
    return jsonify({'success': True, 'resume': resume.to_dict()})


@auth_bp.route('/saved-resumes/<int:resume_id>', methods=['DELETE'])
def delete_saved_resume(resume_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Authentication required.'}), 401

    resume = Resume.query.filter_by(id=resume_id, user_id=user_id).first()
    if not resume:
        return jsonify({'error': 'Resume not found.'}), 404

    try:
        db.session.delete(resume)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Resume deleted successfully.'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Delete failed: {str(e)}'}), 500
