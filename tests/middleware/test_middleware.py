import pytest
from sqlmodel import select

from app.core.config import settings
from app.models.activity import UserActivity
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


async def test_probe_and_docs_requests_are_not_recorded(client, session):
    for path in ("/health", "/health/ready", "/metrics", "/openapi.json"):
        await client.get(path)
    assert (await session.execute(select(UserActivity))).scalars().all() == []


async def test_anonymous_and_failed_requests_are_recorded(client, session):
    await client.get(
        f"{settings.API_V1_STR}/todos/", headers={"User-Agent": "pytest-agent"}
    )
    activity = (await session.execute(select(UserActivity))).scalars().one()
    assert activity.user_id is None
    assert activity.status_code == 401
    assert activity.user_agent == "pytest-agent"


async def test_authenticated_request_records_user(client, session, normal_user):
    await client.get(
        f"{settings.API_V1_STR}/users/me", headers=auth_headers(normal_user)
    )
    activity = (await session.execute(select(UserActivity))).scalars().one()
    assert activity.user_id == normal_user.id
    assert activity.status_code == 200


async def test_logging_failure_does_not_break_request(client, monkeypatch):
    async def boom(**_kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr("app.middleware.activity_logger.create_activity", boom)
    r = await client.get(f"{settings.API_V1_STR}/todos/")
    assert r.status_code == 401
