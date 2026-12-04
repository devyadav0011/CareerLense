import base64
from email.message import EmailMessage
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests

from ..config import Config
from ..models import Integration, OAuthAccount, UserConsent, db
from ..utils.security import decrypt_secret, encrypt_secret


class GmailService:
    """
    Optional Gmail OAuth2 integration with least-privilege scopes, encrypted token storage,
    review-before-send safety, and instant disconnect/revocation.
    """

    SCOPES = 'https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose https://www.googleapis.com/auth/gmail.send'

    @classmethod
    def is_configured(cls) -> bool:
        cid = str(Config.get_runtime('GMAIL_CLIENT_ID', '') or Config.get_runtime('GOOGLE_CLIENT_ID', '')).strip()
        csec = str(Config.get_runtime('GMAIL_CLIENT_SECRET', '') or Config.get_runtime('GOOGLE_CLIENT_SECRET', '')).strip()
        return bool(cid and csec)

    @classmethod
    def get_auth_url(cls, redirect_uri: str, state_token: str) -> str:
        cid = str(Config.get_runtime('GMAIL_CLIENT_ID', '') or Config.get_runtime('GOOGLE_CLIENT_ID', '')).strip()
        if not cid:
            raise ValueError('Gmail OAuth requires GOOGLE_CLIENT_ID / GMAIL_CLIENT_ID to be configured.')
        params = {
            'client_id': cid,
            'redirect_uri': redirect_uri,
            'response_type': 'code',
            'scope': cls.SCOPES,
            'access_type': 'offline',
            'prompt': 'consent',
            'state': state_token,
        }
        return f'https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}'

    @classmethod
    def exchange_code(cls, user_id: int, code: str, redirect_uri: str) -> OAuthAccount:
        cid = str(Config.get_runtime('GMAIL_CLIENT_ID', '') or Config.get_runtime('GOOGLE_CLIENT_ID', '')).strip()
        csec = str(Config.get_runtime('GMAIL_CLIENT_SECRET', '') or Config.get_runtime('GOOGLE_CLIENT_SECRET', '')).strip()
        if not cid or not csec:
            raise ValueError('Gmail OAuth client credentials are not configured.')

        resp = requests.post(
            'https://oauth2.googleapis.com/token',
            data={
                'code': code,
                'client_id': cid,
                'client_secret': csec,
                'redirect_uri': redirect_uri,
                'grant_type': 'authorization_code',
            },
            timeout=15,
        )
        resp.raise_for_status()
        tokens = resp.json()

        acct = OAuthAccount.query.filter_by(user_id=user_id, provider='gmail').first()
        if not acct:
            acct = OAuthAccount(user_id=user_id, provider='gmail', provider_user_id=f'gmail_{user_id}')
            db.session.add(acct)
        acct.access_token_enc = encrypt_secret(tokens.get('access_token'))
        if tokens.get('refresh_token'):
            acct.refresh_token_enc = encrypt_secret(tokens.get('refresh_token'))
        acct.scopes = tokens.get('scope', cls.SCOPES)

        integ = Integration.query.filter_by(user_id=user_id, provider='gmail').first()
        if not integ:
            integ = Integration(user_id=user_id, provider='gmail')
            db.session.add(integ)
        integ.status = 'connected'
        db.session.add(UserConsent(user_id=user_id, consent_type='gmail_oauth', granted=True))
        db.session.commit()
        return acct

    @classmethod
    def get_status(cls, user_id: int) -> Dict[str, Any]:
        acct = OAuthAccount.query.filter_by(user_id=user_id, provider='gmail').first()
        return {
            'configured': cls.is_configured(),
            'connected': bool(acct and acct.access_token_enc),
            'scopes': acct.scopes if acct else None,
        }

    @classmethod
    def disconnect(cls, user_id: int) -> None:
        acct = OAuthAccount.query.filter_by(user_id=user_id, provider='gmail').first()
        if acct:
            token = decrypt_secret(acct.access_token_enc)
            if token:
                try:
                    requests.post('https://oauth2.googleapis.com/revoke', params={'token': token}, timeout=5)
                except Exception:
                    pass
            db.session.delete(acct)
        integ = Integration.query.filter_by(user_id=user_id, provider='gmail').first()
        if integ:
            integ.status = 'disconnected'
        db.session.add(UserConsent(user_id=user_id, consent_type='gmail_oauth', granted=False))
        db.session.commit()

    @classmethod
    def create_or_send_email(
        cls,
        user_id: int,
        to_email: str,
        subject: str,
        body: str,
        send_immediately: bool = False,
        confirmed_by_user: bool = False,
    ) -> Dict[str, Any]:
        if send_immediately and not confirmed_by_user:
            raise PermissionError('Explicit user confirmation is required before sending an email via Gmail.')

        acct = OAuthAccount.query.filter_by(user_id=user_id, provider='gmail').first()
        if not acct or not acct.access_token_enc:
            raise ValueError('Gmail account is not connected.')

        access_token = decrypt_secret(acct.access_token_enc)
        if not access_token:
            raise ValueError('Unable to decrypt Gmail token. Please reconnect Gmail.')

        msg = EmailMessage()
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.set_content(body)
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode('ascii')

        headers = {'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'}
        if send_immediately:
            resp = requests.post(
                'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
                headers=headers,
                json={'raw': raw_b64},
                timeout=15,
            )
        else:
            resp = requests.post(
                'https://gmail.googleapis.com/gmail/v1/users/me/drafts',
                headers=headers,
                json={'message': {'raw': raw_b64}},
                timeout=15,
            )
        resp.raise_for_status()
        return {'success': True, 'sent': send_immediately, 'gmail_response': resp.json()}

    @classmethod
    def scan_application_replies(cls, user_id: int) -> List[Dict[str, Any]]:
        acct = OAuthAccount.query.filter_by(user_id=user_id, provider='gmail').first()
        if not acct or not acct.access_token_enc:
            return []
        access_token = decrypt_secret(acct.access_token_enc)
        if not access_token:
            return []
        resp = requests.get(
            'https://gmail.googleapis.com/gmail/v1/users/me/messages',
            headers={'Authorization': f'Bearer {access_token}'},
            params={'q': 'interview OR application OR recruiter', 'maxResults': 10},
            timeout=15,
        )
        if resp.status_code != 200:
            return []
        msgs = resp.json().get('messages', [])
        return [{'id': m.get('id'), 'threadId': m.get('threadId')} for m in msgs]
