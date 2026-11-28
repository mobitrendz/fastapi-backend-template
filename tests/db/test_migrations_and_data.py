import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from alembic import command
from app.core.config import settings
from app.db import initial_data, maintenance
from app.models.activity import UserActivity
from app.models.system_log import SystemLog
from app.models.user import User, UserRole
from tests.conftest import alembic_config

pytestmark = pytest.mark.asyncio


async def test_models_match_migrations(postgres_url):
    """Fails when a model changes without a matching Alembic migration."""
    await asyncio.to_thread(command.check, alembic_config(postgres_url))


async def test_seed_super_user_is_idempotent(session):
    await initial_data.init()
    await initial_data.init()
    users = (await session.execute(select(User))).scalars().all()
    assert len(users) == 1
    assert users[0].email == settings.SUPER_USER_EMAIL.lower()
    assert users[0].role == UserRole.SUPER


async def test_purge_audit_records(session):
    old = datetime.now(UTC) - timedelta(days=200)
    session.add_all(
        [
            UserActivity(method="GET", path="/old", status_code=200, created_at=old),
            UserActivity(method="GET", path="/new", status_code=200),
            SystemLog(level="ERROR", message="old", created_at=old),
        ]
    )
    await session.commit()

    deleted = await maintenance.purge_audit_records(session=session, days=90)

    assert deleted == {"user_activity": 1, "system_log": 1}
    remaining = (await session.execute(select(UserActivity.path))).scalars().all()
    assert remaining == ["/new"]
