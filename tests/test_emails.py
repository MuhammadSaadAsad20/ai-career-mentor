import smtplib

from app.config import Settings
from app.emails import Email, SMTPSender


def test_the_smtp_sender_delivers_to_the_configured_server(monkeypatch):
    connections, messages = [], []

    class FakeSMTP:
        def __init__(self, host, port, **options):
            connections.append((host, port, options))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def send_message(self, message):
            messages.append(message)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    settings = Settings(smtp_host="mail", smtp_port=2525, email_from="Us <hi@our.example>")
    SMTPSender(settings).send(Email(to="sam@example.com", subject="Hello", body="Héllo Sam\n"))

    # Without local_hostname, Python spends up to a second looking up this computer's name.
    assert connections == [("mail", 2525, {"local_hostname": "our.example", "timeout": 10})]
    [message] = messages
    assert (message["From"], message["To"], message["Subject"]) == (
        "Us <hi@our.example>", "sam@example.com", "Hello",
    )
    assert message.get_content() == "Héllo Sam\n"
