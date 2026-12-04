import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Optional

from ..config import Config
from ..models import Notification, NotificationPreference, User, db


class NotificationService:
    """In-app, email, and push notification dispatcher honoring quiet hours & opt-outs."""

    @classmethod
    def _in_quiet_hours(cls, pref: Optional[NotificationPreference]) -> bool:
        if not pref or not pref.quiet_hours_start or not pref.quiet_hours_end:
            return False
        now_hm = datetime.now(timezone.utc).strftime('%H:%M')
        start, end = pref.quiet_hours_start, pref.quiet_hours_end
        if start <= end:
            return start <= now_hm <= end
        return now_hm >= start or now_hm <= end

    @classmethod
    def notify(
        cls,
        user_id: int,
        event_type: str,
        title: str,
        body: str,
        link_url: Optional[str] = None,
        send_email: bool = False,
    ) -> Optional[Notification]:
        pref = NotificationPreference.query.filter_by(user_id=user_id).first()
        if pref and pref.unsubscribed_all:
            return None
        if cls._in_quiet_hours(pref):
            return None

        notif = Notification(
            user_id=user_id,
            event_type=event_type,
            title=title[:200],
            body=body,
            link_url=link_url,
            channel='in_app',
        )
        db.session.add(notif)
        db.session.commit()

        if send_email and (not pref or pref.email_enabled):
            user = db.session.get(User, user_id)
            if user:
                cls.send_smtp_email(user.email, title, body)
        return notif

    @classmethod
    def send_smtp_email(cls, to_email: str, subject: str, body: str) -> bool:
        host = str(Config.get_runtime('SMTP_HOST', '')).strip()
        user = str(Config.get_runtime('SMTP_USER', '')).strip()
        pwd = str(Config.get_runtime('SMTP_PASSWORD', '')).strip()
        port = int(Config.get_runtime('SMTP_PORT', 587))
        sender = str(Config.get_runtime('EMAIL_FROM', 'noreply@careerlense.xyz'))
        if not host or not user or not pwd:
            return False
        try:
            msg = EmailMessage()
            msg['Subject'] = subject
            msg['From'] = sender
            msg['To'] = to_email
            msg.set_content(body)
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                smtp.starttls()
                smtp.login(user, pwd)
                smtp.send_message(msg)
            return True
        except Exception:
            return False
