import pytest

from oddjobs.adapters import mail
from oddjobs.adapters.mail import Mailer, mailer_from_env

ENV = {
    "ALERT_SMTP_HOST": "smtp.example.com",
    "ALERT_SMTP_PORT": "2525",
    "ALERT_SMTP_USERNAME": "alerts@example.com",
    "ALERT_SMTP_PASSWORD": "secret",
    "ALERT_EMAIL_FROM": "from@example.com",
    "ALERT_EMAIL_TO": "me@example.com",
}


@pytest.mark.parametrize("missing", ["ALERT_SMTP_HOST", "ALERT_EMAIL_TO"])
def test_no_mailer_without_a_server_and_recipient(missing):
    assert mailer_from_env({**ENV, missing: ""}) is None


def test_send_uses_starttls_then_logs_in(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, context):
            calls.append(("starttls",))

        def login(self, user, password):
            calls.append(("login", user, password))

        def send_message(self, message):
            calls.append(("send", message["From"], message["To"], message["Subject"], message.get_content()))

    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    mailer = mailer_from_env(ENV)
    assert isinstance(mailer, Mailer)
    mailer.send("Hi", "Body")
    assert calls == [
        ("connect", "smtp.example.com", 2525),
        ("starttls",),
        ("login", "alerts@example.com", "secret"),
        ("send", "from@example.com", "me@example.com", "Hi", "Body\n"),
    ]
