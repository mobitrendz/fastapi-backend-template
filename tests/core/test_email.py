"""Email rendering uses the real compiled templates (regression: they were missing)."""

from unittest.mock import MagicMock

import pytest

from app.core import email as email_module
from app.core.config import settings

# The autouse `outbox` fixture replaces send_email; keep a reference to the real one.
REAL_SEND_EMAIL = email_module.send_email


@pytest.mark.parametrize(
    "template", ["test_email.html", "reset_password.html", "new_account.html"]
)
def test_compiled_templates_exist(template):
    assert (email_module.TEMPLATES_DIR / template).is_file()


def test_reset_email_contains_link():
    data = email_module.generate_reset_password_email("a@example.com", token="tok123")
    assert f"{settings.FRONTEND_HOST}/reset-password?token=tok123" in data.html_content
    assert f"{settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS} hours" in data.html_content


def test_new_account_email_has_no_password_placeholder():
    data = email_module.generate_new_account_email("a@example.com")
    assert "Password:" not in data.html_content
    assert settings.PROJECT_NAME in data.subject


def test_templates_are_autoescaped():
    html = email_module.render_email_template(
        template_name="test_email.html",
        context={"project_name": "P", "email": "<script>alert(1)</script>"},
    )
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_send_email_skipped_when_smtp_disabled(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    sent = MagicMock()
    monkeypatch.setattr(email_module, "Message", sent)
    REAL_SEND_EMAIL(email_to="a@example.com", subject="s", html_content="h")
    sent.assert_not_called()


def test_send_email_uses_smtp_settings(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "EMAILS_FROM_EMAIL", "noreply@example.com")
    monkeypatch.setattr(settings, "SMTP_TLS", True)
    monkeypatch.setattr(settings, "SMTP_USER", "user")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "pass")
    message_cls = MagicMock()
    monkeypatch.setattr(email_module, "Message", message_cls)

    REAL_SEND_EMAIL(email_to="a@example.com", subject="s", html_content="h")

    smtp = message_cls.return_value.send.call_args.kwargs["smtp"]
    assert smtp == {
        "host": "smtp.example.com",
        "port": settings.SMTP_PORT,
        "tls": True,
        "user": "user",
        "password": "pass",
    }


def test_send_email_ssl(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "EMAILS_FROM_EMAIL", "noreply@example.com")
    monkeypatch.setattr(settings, "SMTP_TLS", False)
    monkeypatch.setattr(settings, "SMTP_SSL", True)
    message_cls = MagicMock()
    monkeypatch.setattr(email_module, "Message", message_cls)
    REAL_SEND_EMAIL(email_to="a@example.com")
    assert message_cls.return_value.send.call_args.kwargs["smtp"]["ssl"] is True
