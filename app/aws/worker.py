"""Lambda worker: queued emails and scheduled jobs.

A second Lambda function runs this small ASGI app (``uvicorn app.aws.worker:app``)
from the same package as the API, behind the AWS Lambda Web Adapter. The adapter
POSTs every non-HTTP event to ``/events`` and returns the JSON response as the
function result. The function has no URL, so only AWS services invoke it:

- **SQS batch** (``{"Records": [...]}``): each record is an email queued by
  ``app.core.email.queue_email``. Failed records are returned as
  ``batchItemFailures``, so SQS retries only those and finally moves them to
  the dead-letter queue.
- **Scheduled purge** (``{"job": "purge"}``, optional ``"days"``): deletes old
  audit rows, like ``python -m app.db.maintenance``.
"""

import json
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core import email as email_utils
from app.core.config import settings
from app.core.exceptions import problem
from app.core.logger import setup_logging
from app.db import database
from app.db.maintenance import purge_audit_records

setup_logging()
logger = structlog.get_logger(__name__)

app = FastAPI(
    title=f"{settings.PROJECT_NAME} worker",
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)


async def _send_queued_emails(records: list[dict[str, Any]]) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    for record in records:
        message_id = str(record.get("messageId", ""))
        try:
            payload = json.loads(record["body"])
            await run_in_threadpool(
                email_utils.send_email,
                email_to=payload["email_to"],
                subject=payload["subject"],
                html_content=payload["html_content"],
            )
        except Exception:
            logger.exception("Queued email failed", message_id=message_id)
            failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}


async def _purge(days: int) -> dict[str, Any]:
    async with database.async_session_maker() as session:
        deleted = await purge_audit_records(session=session, days=days)
    logger.info("Audit records purged", days=days, **deleted)
    return {"deleted": deleted}


@app.post("/events", response_model=None)
async def handle_event(request: Request) -> dict[str, Any] | JSONResponse:
    try:
        event = await request.json()
    except ValueError:
        event = None

    if isinstance(event, dict):
        records = event.get("Records")
        if isinstance(records, list):
            return await _send_queued_emails(records)
        if event.get("job") == "purge":
            days = event.get("days", settings.AUDIT_RETENTION_DAYS)
            if isinstance(days, int) and not isinstance(days, bool) and days > 0:
                return await _purge(days)

    logger.warning("Unsupported worker event")
    return problem(status=400, detail="Unsupported event.", instance="/events")
