"""Plain-text email over SMTP with STARTTLS, using the server's alert mail settings."""
from __future__ import annotations

import smtplib
import ssl
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.message import EmailMessage


@dataclass(frozen=True)
class Mailer:
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    sender: str
    recipient: str

    def send(self, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = self.recipient
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self.username:
                smtp.login(self.username, self.password)
            smtp.send_message(message)


def mailer_from_env(env: Mapping[str, str]) -> Mailer | None:
    """None (email off) unless both a server and a recipient are configured."""
    host, recipient = env.get("ALERT_SMTP_HOST"), env.get("ALERT_EMAIL_TO")
    if not host or not recipient:
        return None
    username = env.get("ALERT_SMTP_USERNAME", "")
    return Mailer(
        host=host,
        port=int(env.get("ALERT_SMTP_PORT") or 587),
        username=username,
        password=env.get("ALERT_SMTP_PASSWORD", ""),
        sender=env.get("ALERT_EMAIL_FROM") or username,
        recipient=recipient,
    )
