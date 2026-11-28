"""Transactional email rendering and delivery.

Templates are authored in MJML (``app/email-templates/src``) and compiled to
HTML (``app/email-templates/build``) with ``scripts/build-email-templates.sh``.

``send_email`` is blocking (SMTP), so call it through FastAPI
``BackgroundTasks`` (or a job queue), never directly from an async handler.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import structlog
from emails.message import Message
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.config import settings

logger = structlog.get_logger(__name__)

TEMPLATES_DIR = Path(__file__).parent.parent / "email-templates" / "build"


@dataclass(frozen=True)
class EmailData:
    html_content: str
    subject: str


@lru_cache(maxsize=1)
def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html"]),
        auto_reload=False,
    )


def render_email_template(*, template_name: str, context: dict[str, Any]) -> str:
    return _environment().get_template(template_name).render(context)


def generate_test_email(email_to: str) -> EmailData:
    return EmailData(
        subject=f"{settings.PROJECT_NAME} - Test email",
        html_content=render_email_template(
            template_name="test_email.html",
            context={"project_name": settings.PROJECT_NAME, "email": email_to},
        ),
    )


def generate_reset_password_email(email_to: str, token: str) -> EmailData:
    link = f"{settings.FRONTEND_HOST}/reset-password?token={token}"
    return EmailData(
        subject=f"{settings.PROJECT_NAME} - Password recovery",
        html_content=render_email_template(
            template_name="reset_password.html",
            context={
                "project_name": settings.PROJECT_NAME,
                "username": email_to,
                "email": email_to,
                "valid_hours": settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS,
                "link": link,
            },
        ),
    )


def generate_new_account_email(email_to: str) -> EmailData:
    return EmailData(
        subject=f"{settings.PROJECT_NAME} - New account",
        html_content=render_email_template(
            template_name="new_account.html",
            context={
                "project_name": settings.PROJECT_NAME,
                "username": email_to,
                "email": email_to,
                "link": settings.FRONTEND_HOST,
            },
        ),
    )


def send_email(*, email_to: str, subject: str = "", html_content: str = "") -> None:
    if not settings.emails_enabled:
        logger.warning("Email not sent: SMTP is not configured", subject=subject)
        return

    message = Message(
        subject=subject,
        html=html_content,
        mail_from=(settings.EMAILS_FROM_NAME, str(settings.EMAILS_FROM_EMAIL)),
    )
    smtp_options: dict[str, Any] = {
        "host": settings.SMTP_HOST,
        "port": settings.SMTP_PORT,
    }
    if settings.SMTP_TLS:
        smtp_options["tls"] = True
    elif settings.SMTP_SSL:
        smtp_options["ssl"] = True
    if settings.SMTP_USER:
        smtp_options["user"] = settings.SMTP_USER
    if settings.SMTP_PASSWORD:
        smtp_options["password"] = settings.SMTP_PASSWORD

    response = message.send(to=email_to, smtp=smtp_options)
    logger.info("Email sent", subject=subject, status_code=response.status_code)
