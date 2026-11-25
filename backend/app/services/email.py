import asyncio
import logging
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class BaseEmailSender(ABC):
    @abstractmethod
    async def send_email(self, to_email: str, subject: str, body_text: str) -> None:
        pass


class ConsoleEmailSender(BaseEmailSender):
    async def send_email(self, to_email: str, subject: str, body_text: str) -> None:
        logger.info(
            "\n=== [DEV EMAIL] ===\nTo: %s\nSubject: %s\n%s\n===================",
            to_email,
            subject,
            body_text,
        )


class SMTPEmailSender(BaseEmailSender):
    async def send_email(self, to_email: str, subject: str, body_text: str) -> None:
        if not settings.SMTP_HOST:
            logger.warning("SMTP_HOST is not configured; falling back to ConsoleEmailSender.")
            await ConsoleEmailSender().send_email(to_email, subject, body_text)
            return

        msg = EmailMessage()
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body_text)

        def _send_sync():
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)

        await asyncio.to_thread(_send_sync)


def get_email_sender() -> BaseEmailSender:
    if settings.EMAIL_BACKEND.lower() == "smtp":
        return SMTPEmailSender()
    return ConsoleEmailSender()
