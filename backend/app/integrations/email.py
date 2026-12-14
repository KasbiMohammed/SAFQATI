import logging
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger("safqati.email")


class EmailAdapter(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class LogEmailAdapter:
    """Development adapter: logs emails instead of sending them.
    NOT connected to a real email provider - swap via EMAIL_PROVIDER."""

    def send(self, to: str, subject: str, body: str) -> None:
        logger.info("EMAIL to=%s subject=%s body=%s", to, subject, body)


class SmtpEmailAdapter:
    """Placeholder for a real SMTP/provider adapter (Phase: notifications)."""

    def send(self, to: str, subject: str, body: str) -> None:
        raise NotImplementedError("SMTP adapter not configured yet")


def get_email_adapter() -> EmailAdapter:
    settings = get_settings()
    if settings.email_provider == "smtp":
        return SmtpEmailAdapter()
    return LogEmailAdapter()
