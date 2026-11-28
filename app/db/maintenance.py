"""Data retention for audit tables.

Delete ``user_activity`` and ``system_log`` rows older than
``AUDIT_RETENTION_DAYS``. Schedule it (cron, Kubernetes CronJob, CI schedule):

    python -m app.db.maintenance            # uses AUDIT_RETENTION_DAYS
    python -m app.db.maintenance --days 30
"""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import setup_logging
from app.db import database
from app.models.activity import UserActivity
from app.models.system_log import SystemLog

logger = structlog.get_logger(__name__)


async def purge_audit_records(*, session: AsyncSession, days: int) -> dict[str, int]:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    deleted: dict[str, int] = {}
    for model in (UserActivity, SystemLog):
        result = await session.execute(
            delete(model).where(cast(Any, model.created_at) < cutoff)
        )
        deleted[model.__tablename__] = cast(Any, result).rowcount or 0
    await session.commit()
    return deleted


async def main(days: int) -> None:
    try:
        async with database.async_session_maker() as session:
            deleted = await purge_audit_records(session=session, days=days)
        logger.info("Audit records purged", days=days, **deleted)
    finally:
        await database.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=settings.AUDIT_RETENTION_DAYS)
    setup_logging()
    asyncio.run(main(parser.parse_args().days))
