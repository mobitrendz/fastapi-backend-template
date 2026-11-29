"""queue_email: BackgroundTasks by default, SQS when EMAIL_QUEUE_URL is set."""

import json
from unittest.mock import MagicMock

import pytest
from fastapi import BackgroundTasks

from app.core import email as email_module
from app.core.config import settings

QUEUE_URL = "https://sqs.eu-west-1.amazonaws.com/123456789012/emails"


@pytest.mark.asyncio
async def test_without_queue_uses_background_tasks(monkeypatch, outbox):
    monkeypatch.setattr(settings, "EMAIL_QUEUE_URL", None)
    tasks = BackgroundTasks()
    await email_module.queue_email(
        tasks, email_to="a@example.com", subject="s", html_content="h"
    )
    await tasks()
    assert outbox.last() == {"to": "a@example.com", "subject": "s", "html": "h"}


@pytest.mark.asyncio
async def test_with_queue_sends_to_sqs(monkeypatch, outbox):
    monkeypatch.setattr(settings, "EMAIL_QUEUE_URL", QUEUE_URL)
    client = MagicMock()
    monkeypatch.setattr(email_module, "_sqs_client", lambda: client)
    tasks = BackgroundTasks()

    await email_module.queue_email(
        tasks, email_to="a@example.com", subject="s", html_content="<p>h</p>"
    )

    assert tasks.tasks == []
    assert outbox.messages == []
    kwargs = client.send_message.call_args.kwargs
    assert kwargs["QueueUrl"] == QUEUE_URL
    assert json.loads(kwargs["MessageBody"]) == {
        "email_to": "a@example.com",
        "subject": "s",
        "html_content": "<p>h</p>",
    }


@pytest.mark.asyncio
async def test_queue_failure_is_logged_not_raised(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_QUEUE_URL", QUEUE_URL)
    client = MagicMock()
    client.send_message.side_effect = RuntimeError("sqs down")
    monkeypatch.setattr(email_module, "_sqs_client", lambda: client)

    await email_module.queue_email(
        BackgroundTasks(), email_to="a@example.com", subject="s", html_content="h"
    )
    client.send_message.assert_called_once()


def test_sqs_client_is_cached(monkeypatch):
    created = MagicMock(side_effect=lambda service: object())
    monkeypatch.setattr(email_module.boto3, "client", created)
    email_module._sqs_client.cache_clear()
    try:
        assert email_module._sqs_client() is email_module._sqs_client()
        created.assert_called_once_with("sqs")
    finally:
        email_module._sqs_client.cache_clear()
