import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.config import Settings

log = logging.getLogger("email")


class EmailAdapter(Protocol):
    name: str

    async def send(self, to: str, subject: str, body: str) -> None: ...


def _mask(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}"


class ConsoleEmailAdapter:
    """Development adapter: no network, records the send in structured logs."""

    name = "local-console"

    async def send(self, to: str, subject: str, body: str) -> None:
        log.info("email delivered (local adapter)", extra={"to": _mask(to), "subject": subject, "chars": len(body)})


class SmtpEmailAdapter:
    name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _send_sync(self, to: str, subject: str, body: str) -> None:
        s = self.settings
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = s.email_from, to, subject
        message.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(message)

    async def send(self, to: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_sync, to, subject, body)


def build_email_adapter(settings: Settings) -> EmailAdapter:
    return SmtpEmailAdapter(settings) if settings.email_provider == "smtp" else ConsoleEmailAdapter()
