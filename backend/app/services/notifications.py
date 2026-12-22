"""Outbound notifications. Local-first: SMTP to a self-hosted MTA (Postfix,
Mailpit in dev); SMS gateway adapter is a Phase 2 seam."""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage as MimeMessage
from email.utils import formataddr, formatdate, make_msgid
from typing import Protocol

import httpx

from app.core.config import Mailbox, Settings

logger = logging.getLogger("gumanext.notifications")


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str | None = None
    headers: dict[str, str] = field(default_factory=dict)  # e.g. List-Unsubscribe
    mailbox: Mailbox | None = None  # send from this mailbox instead of the single SMTP account


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class SmsSender(Protocol):
    def send(self, phone: str, text: str) -> None: ...


class ConsoleEmailSender:
    def send(self, message: EmailMessage) -> None:
        logger.info("EMAIL to=%s subject=%r\n%s", message.to, message.subject, message.text)


class MemoryEmailSender:
    """Test double that records messages."""

    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.outbox.append(message)


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, message: EmailMessage) -> None:
        box = message.mailbox
        mime = MimeMessage()
        if box is not None:
            display = box.name or self.settings.sender_name
            mime["From"] = formataddr((display, box.address)) if display else box.address
            mime["Reply-To"] = box.address
            mime["Message-ID"] = make_msgid(domain=box.address.rpartition("@")[2])
            mime["Date"] = formatdate(localtime=False)
        else:
            mime["From"] = self.settings.email_from
        mime["To"] = message.to
        mime["Subject"] = message.subject
        for name, value in message.headers.items():
            mime[name] = value
        mime.set_content(message.text)
        if message.html:
            mime.add_alternative(message.html, subtype="html")
        host, port, user, password, tls = (
            (box.smtp_host, box.smtp_port, box.smtp_user, box.smtp_password, box.smtp_use_tls) if box is not None
            else (self.settings.smtp_host, self.settings.smtp_port, self.settings.smtp_user,
                  self.settings.smtp_password, self.settings.smtp_use_tls))
        client = smtplib.SMTP_SSL(host, port, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
        with client as smtp:
            if tls and port != 465:
                smtp.starttls()
            if user and password:
                smtp.login(user, password)
            smtp.send_message(mime)


class ConsoleSmsSender:
    def send(self, phone: str, text: str) -> None:
        logger.info("SMS to=%s: %s", phone, text)


class HttpSmsSender:
    """Posts each text to an SMS gateway you run or rent (`SMS_GATEWAY_URL`). Any 2xx answer means accepted;
    anything else raises, so the caller records the failure and retries."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        if not settings.sms_gateway_url:
            raise ValueError("SMS_BACKEND=http needs SMS_GATEWAY_URL")
        self.settings = settings
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)

    def send(self, phone: str, text: str) -> None:
        s = self.settings
        payload = {"to": f"+{phone.lstrip('+')}", "message": text}
        if s.sms_sender_id:
            payload["sender"] = s.sms_sender_id
        headers = {"Authorization": f"Bearer {s.sms_gateway_token}"} if s.sms_gateway_token else {}
        self.client.post(s.sms_gateway_url or "", json=payload, headers=headers).raise_for_status()


class MemorySmsSender:
    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    def send(self, phone: str, text: str) -> None:
        self.outbox.append((phone, text))
