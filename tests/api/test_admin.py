"""Activities, dashboards, system logs and admin utilities."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app
from app.models.system_log import SystemLog
from app.models.user import UserRole
from tests.conftest import Outbox, UserFactory, auth_headers

API = settings.API_V1_STR
pytestmark = pytest.mark.asyncio


# --- Activities ------------------------------------------------------------------
async def test_requests_are_recorded_as_activities(client, normal_user):
    headers = auth_headers(normal_user)
    await client.get(f"{API}/todos/", headers=headers)
    r = await client.get(f"{API}/activities/me", headers=headers)
    assert r.status_code == 200
    paths = [a["path"] for a in r.json()["data"]]
    assert f"{API}/todos/" in paths
    assert all(a["user_id"] == str(normal_user.id) for a in r.json()["data"])


async def test_all_activities_super_only(client, super_user, admin_user):
    assert (
        await client.get(f"{API}/activities/", headers=auth_headers(admin_user))
    ).status_code == 403
    r = await client.get(f"{API}/activities/", headers=auth_headers(super_user))
    assert r.status_code == 200
    assert r.json()["total"] >= 1  # at least the admin's rejected request


# --- Dashboards --------------------------------------------------------------------
async def test_super_dashboard(client, super_user, admin_user):
    assert (
        await client.get(f"{API}/dashboard/stats", headers=auth_headers(admin_user))
    ).status_code == 403
    r = await client.get(f"{API}/dashboard/stats", headers=auth_headers(super_user))
    assert r.status_code == 200
    body = r.json()
    assert body["users"]["total_users"] == 2
    assert {"cpu_usage", "memory_usage"} <= body["server"].keys()


async def test_admin_dashboard(client, make_user: UserFactory, admin_user, normal_user):
    await client.get(f"{API}/todos/", headers=auth_headers(normal_user))
    r = await client.get(
        f"{API}/admin/dashboard/stats", headers=auth_headers(admin_user)
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total_regular_users"] == 1
    assert body["total_activities_24h"] >= 1
    assert body["top_active_users"][0]["email"] == normal_user.email

    user = await make_user(UserRole.USER)
    r = await client.get(f"{API}/admin/dashboard/stats", headers=auth_headers(user))
    assert r.status_code == 403


# --- Errors & system logs ----------------------------------------------------------
async def test_unhandled_error_is_logged_and_hidden(super_user):
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        headers = auth_headers(super_user)
        r = await c.get(
            f"{API}/admin/dashboard/error-test",
            headers={**headers, "X-Request-ID": "test-request-42"},
        )
        assert r.status_code == 500
        assert r.headers["content-type"] == "application/problem+json"
        assert "deliberate" not in r.text  # internals are not leaked

        logs = await c.get(
            f"{API}/admin/dashboard/logs", headers=headers, params={"level": "ERROR"}
        )
    body = logs.json()
    assert body["total"] == 1
    assert body["items"][0]["message"] == "This is a deliberate test error."
    assert "RuntimeError" in body["items"][0]["stack_trace"]
    assert body["items"][0]["request_id"] == "test-request-42"
    assert "context" not in body["items"][0]  # client IP and query stay private


async def test_system_logs_super_only_and_bounded(client, super_user, admin_user):
    assert (
        await client.get(
            f"{API}/admin/dashboard/logs", headers=auth_headers(admin_user)
        )
    ).status_code == 403
    for params in (
        {"size": 101},
        {"page": 0},
        {"q": "x" * 201},
        {"q": "a\x00b"},
        {"level": "a\x00b"},
    ):
        r = await client.get(
            f"{API}/admin/dashboard/logs",
            headers=auth_headers(super_user),
            params=params,
        )
        assert r.status_code == 422, params


async def test_system_logs_paginated_newest_first(client, session, super_user):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    session.add_all(
        SystemLog(level="ERROR", message=f"log {i}", created_at=start + timedelta(i))
        for i in range(5)
    )
    await session.commit()

    r = await client.get(
        f"{API}/admin/dashboard/logs",
        headers=auth_headers(super_user),
        params={"page": 2, "size": 2},
    )
    body = r.json()
    assert (body["total"], body["pages"], body["page"]) == (5, 3, 2)
    assert [item["message"] for item in body["items"]] == ["log 2", "log 1"]


async def test_system_logs_search(client, session, super_user):
    actor = uuid.uuid4()
    session.add_all(
        [
            SystemLog(level="ERROR", message="Disk 100% full"),
            SystemLog(level="ERROR", message="boom", path="/api/v1/todos"),
            SystemLog(level="ERROR", message="other", user_id=actor),
        ]
    )
    await session.commit()

    async def search(q: str) -> list[str]:
        r = await client.get(
            f"{API}/admin/dashboard/logs",
            headers=auth_headers(super_user),
            params={"q": q},
        )
        assert r.json()["total"] == len(r.json()["items"])
        return [item["message"] for item in r.json()["items"]]

    assert await search("DISK") == ["Disk 100% full"]
    assert await search("todos") == ["boom"]
    assert await search(str(actor)[:8]) == ["other"]
    # Wildcards are matched literally
    assert await search("%") == ["Disk 100% full"]
    assert await search("_") == []


# --- Test email ----------------------------------------------------------------------
async def test_test_email_requires_super(client, admin_user):
    """Regression: /test-email/ used to be public (an open relay)."""
    r = await client.post(
        f"{API}/admin/dashboard/test-email",
        headers=auth_headers(admin_user),
        params={"email_to": "x@example.com"},
    )
    assert r.status_code == 403
    assert (
        await client.post("/test-email/", params={"email_to": "x@example.com"})
    ).status_code == 404


async def test_test_email_sends_rendered_template(client, super_user, outbox: Outbox):
    r = await client.post(
        f"{API}/admin/dashboard/test-email",
        headers=auth_headers(super_user),
        params={"email_to": "check@example.com"},
    )
    assert r.status_code == 202
    mail = outbox.last()
    assert mail["to"] == "check@example.com"
    assert "check@example.com" in mail["html"]
