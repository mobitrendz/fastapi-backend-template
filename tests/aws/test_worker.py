"""Lambda worker: SQS email batches and the scheduled purge job."""

import json
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.aws.worker import app as worker_app
from app.core import email as email_module
from app.models.activity import UserActivity

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def worker():
    async with AsyncClient(
        transport=ASGITransport(app=worker_app), base_url="http://worker"
    ) as c:
        yield c


def _record(message_id: str, body: object) -> dict:
    return {
        "messageId": message_id,
        "body": body if isinstance(body, str) else json.dumps(body),
    }


async def test_sqs_batch_sends_emails(worker, outbox):
    r = await worker.post(
        "/events",
        json={
            "Records": [
                _record(
                    "m1",
                    {"email_to": "a@example.com", "subject": "s", "html_content": "h"},
                )
            ]
        },
    )
    assert r.status_code == 200
    assert r.json() == {"batchItemFailures": []}
    assert outbox.last() == {"to": "a@example.com", "subject": "s", "html": "h"}


async def test_sqs_batch_reports_only_failed_records(worker, monkeypatch):
    sent: list[str] = []

    def flaky_send(*, email_to: str, **_message: str) -> None:
        if email_to == "bad@example.com":
            raise OSError("smtp down")
        sent.append(email_to)

    monkeypatch.setattr(email_module, "send_email", flaky_send)
    ok = {"email_to": "ok@example.com", "subject": "s", "html_content": "h"}
    bad = {**ok, "email_to": "bad@example.com"}
    r = await worker.post(
        "/events",
        json={
            "Records": [
                _record("m1", ok),
                _record("m2", bad),
                _record("m3", "not json"),
            ]
        },
    )
    assert r.json() == {
        "batchItemFailures": [{"itemIdentifier": "m2"}, {"itemIdentifier": "m3"}]
    }
    assert sent == ["ok@example.com"]


async def test_purge_job_deletes_old_audit_rows(worker, session):
    now = datetime.now(UTC)
    for created_at in (now - timedelta(days=40), now):
        session.add(
            UserActivity(
                method="GET",
                path="/x",
                status_code=200,
                created_at=created_at,
            )
        )
    await session.commit()

    r = await worker.post("/events", json={"job": "purge", "days": 30})

    assert r.status_code == 200
    assert r.json()["deleted"]["user_activity"] == 1
    session.expire_all()
    remaining = (await session.execute(select(UserActivity))).scalars().all()
    assert len(remaining) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"job": "unknown"},
        {"job": "purge", "days": 0},
        {"job": "purge", "days": "30"},
        {"job": "purge", "days": True},
        ["not", "an", "object"],
    ],
)
async def test_unsupported_events_are_rejected(worker, payload):
    r = await worker.post("/events", json=payload)
    assert r.status_code == 400
    assert r.json()["status"] == 400


async def test_invalid_json_is_rejected(worker):
    r = await worker.post("/events", content=b"{not json")
    assert r.status_code == 400
