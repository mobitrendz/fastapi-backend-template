"""Transactional email rendering and delivery.

Templates are authored in MJML (``app/email-templates/src``) and compiled to
HTML (``app/email-templates/build``) with ``scripts/build-email-templates.sh``.

``send_email`` is blocking (SMTP). Endpoints call ``queue_email`` instead: it
uses FastAPI ``BackgroundTasks`` by default, or the SQS queue named by
``EMAIL_QUEUE_URL`` (AWS Lambda), whose worker calls ``send_email``.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import boto3
import structlog
from emails.message import Message
from fastapi import BackgroundTasks
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.concurrency import run_in_threadpool

from app.core.config import settings

if TYPE_CHECKING:
    from types_boto3_sqs import SQSClient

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


@lru_cache(maxsize=1)
def _sqs_client() -> "SQSClient":
    return boto3.client("sqs")


def _enqueue(queue_url: str, body: str) -> None:
    _sqs_client().send_message(QueueUrl=queue_url, MessageBody=body)


async def queue_email(
    background_tasks: BackgroundTasks,
    *,
    email_to: str,
    subject: str,
    html_content: str,
) -> None:
    """Send an email after the request, without blocking the event loop.

    With ``EMAIL_QUEUE_URL`` set, the message goes to SQS (the worker sends it).
    Otherwise it runs as a ``BackgroundTasks`` task. Failures are logged and
    never raised, so the response (for example password recovery) does not
    reveal whether an email was sent.
    """
    if not settings.EMAIL_QUEUE_URL:
        background_tasks.add_task(
            send_email, email_to=email_to, subject=subject, html_content=html_content
        )
        return

    body = json.dumps(
        {"email_to": email_to, "subject": subject, "html_content": html_content}
    )
    try:
        await run_in_threadpool(_enqueue, settings.EMAIL_QUEUE_URL, body)
    except Exception:
        logger.exception("Email could not be queued", subject=subject)
