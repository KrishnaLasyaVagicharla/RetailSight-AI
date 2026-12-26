"""Optional SMTP email sender for secure password reset links.

Never logs reset tokens or credentials. If SMTP is not configured, callers are
told honestly so the UI never pretends an email was sent.
"""
from __future__ import annotations

from email.message import EmailMessage
import smtplib
from app.database.config import settings


def is_smtp_configured() -> bool:
    return bool(
        (settings.SMTP_HOST or "").strip()
        and (settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME or "").strip()
    )


def send_password_reset_email(to_email: str, raw_token: str) -> tuple[bool, str]:
    """Send password reset email via configured SMTP server.

    Returns (sent, reason_code). Never logs `raw_token`.
    """
    if not is_smtp_configured():
        return False, "not_configured"

    sender = (settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME).strip()
    base_url = (settings.PASSWORD_RESET_URL_BASE or "http://localhost:5173").rstrip("/")
    reset_link = f"{base_url}/login?reset_token={raw_token}"

    msg = EmailMessage()
    msg["Subject"] = "RetailSight AI – Password Reset Request"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        "Hello,\n\n"
        "We received a request to reset your RetailSight AI account password.\n"
        f"This link expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes and can be used once.\n\n"
        f"Reset link: {reset_link}\n"
        f"Or enter this reset token on the Forgot Password screen: {raw_token}\n\n"
        "If you did not request a password reset, you can safely ignore this email.\n\n"
        "— RetailSight AI"
    )

    try:
        with smtplib.SMTP(settings.SMTP_HOST.strip(), int(settings.SMTP_PORT), timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME.strip(), settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True, "sent"
    except Exception:
        return False, "send_failed"
