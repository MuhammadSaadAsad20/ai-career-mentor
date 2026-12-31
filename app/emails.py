"""Sending email. The rest of the app depends only on the EmailSender interface."""

import logging
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr
from functools import lru_cache
from typing import Protocol

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


# What services receive: a way to hand over an email without waiting for it to be sent.
QueueEmail = Callable[[Email], None]


class EmailSender(Protocol):
    def send(self, email: Email) -> None: ...


class SMTPSender:
    def __init__(self, settings: Settings):
        self._host = settings.smtp_host
        self._port = settings.smtp_port
        self._from = settings.email_from
        self._tls = settings.smtp_tls
        self._username = settings.smtp_username
        self._password = settings.smtp_password
        # How we introduce ourselves to the mail server. By default Python looks up this
        # computer's own name, which can take a second and gives that name away.
        self._own_name = parseaddr(settings.email_from)[1].partition("@")[2]

    def send(self, email: Email) -> None:
        message = EmailMessage()
        message["From"] = self._from
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)
        with self._connect() as server:
            if self._username and self._password:
                server.login(self._username, self._password.get_secret_value())
            server.send_message(message)

    def _connect(self) -> smtplib.SMTP:
        options = {"local_hostname": self._own_name, "timeout": SEND_TIMEOUT_SECONDS}
        if not self._tls:
            return smtplib.SMTP(self._host, self._port, **options)
        # By default Python does not check who is at the other end, so ask for that.
        return smtplib.SMTP_SSL(self._host, self._port, context=_verified_tls(), **options)


@lru_cache
def _verified_tls() -> ssl.SSLContext:
    """Loads every trusted certificate authority, so do it once and not for each email."""
    return ssl.create_default_context()


def get_email_sender() -> EmailSender:
    return SMTPSender(get_settings())


def send_or_log(sender: EmailSender, email: Email) -> None:
    """Send an email after the response. The Candidate can ask for another if this fails."""
    try:
        sender.send(email)
    except Exception as exc:
        # Log only the type: the message can contain the address.
        logger.error("email_failed error=%s", type(exc).__name__)
    else:
        logger.info("email_sent")
