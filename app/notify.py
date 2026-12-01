"""Deliver notifications: in-app (+ browser), email, ntfy push and webhooks."""
import logging
import smtplib
from email.message import EmailMessage

import httpx

from .config import settings
from .db import Notification, User

log = logging.getLogger("jobscout.notify")


def email_configured() -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def notify(session, user: User, title: str, body: str, link: str = "") -> list[str]:
    """Create an in-app notification and push it to every channel the user enabled.

    Returns a list of delivery errors (empty on success).
    """
    session.add(Notification(user_id=user.id, title=title, body=body, link=link))
    session.commit()
    errors = []
    full_link = f"{settings.base_url}{link}" if link.startswith("/") else link

    if user.notify_email and email_configured():
        try:
            msg = EmailMessage()
            msg["Subject"] = title
            msg["From"] = settings.smtp_from
            msg["To"] = user.email
            msg.set_content(f"{body}\n\n{full_link}".strip())
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as s:
                if settings.smtp_tls:
                    s.starttls()
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        except Exception as e:  # noqa: BLE001
            errors.append(f"email: {e}")

    if user.ntfy_topic:
        try:
            headers = {"Title": title.encode("ascii", "ignore").decode(), "Tags": "briefcase"}
            if full_link:
                headers["Click"] = full_link
            httpx.post(f"{settings.ntfy_server}/{user.ntfy_topic}", content=body.encode(),
                       headers=headers, timeout=15).raise_for_status()
        except Exception as e:  # noqa: BLE001
            errors.append(f"ntfy: {e}")

    if user.webhook_url:
        try:
            text = f"**{title}**\n{body}\n{full_link}".strip()
            # "content" works for Discord, "text" for Slack/Mattermost/Google Chat.
            httpx.post(user.webhook_url, json={"content": text[:1900], "text": text,
                                               "title": title, "body": body, "link": full_link},
                       timeout=15).raise_for_status()
        except Exception as e:  # noqa: BLE001
            errors.append(f"webhook: {e}")

    for e in errors:
        log.warning("Notification delivery failed for user %s: %s", user.id, e)
    return errors
