import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger("safqati.email")


class EmailAdapter(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class LogEmailAdapter:
    """Development adapter: logs emails instead of sending them."""

    def send(self, to: str, subject: str, body: str) -> None:
        logger.info("EMAIL to=%s subject=%s body=%s", to, subject, body)


class SmtpEmailAdapter:
    """SMTP adapter (Phase 5). Requires SMTP_HOST/SMTP_PORT in settings;
    STARTTLS by default, AUTH only when SMTP_USERNAME is set."""

    def send(self, to: str, subject: str, body: str) -> None:
        s = get_settings()
        if not s.smtp_host:
            raise RuntimeError("SMTP_HOST not configured")
        msg = EmailMessage()
        msg["From"] = s.email_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_use_tls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(msg)
        logger.info("SMTP email sent to=%s subject=%s", to, subject)


def get_email_adapter() -> EmailAdapter:
    settings = get_settings()
    if settings.email_provider == "smtp":
        return SmtpEmailAdapter()
    return LogEmailAdapter()
