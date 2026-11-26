"""Cross-cutting HTTP behaviour: health probes, errors, headers, rate limits."""

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.core.limiter import limiter
from app.db import database
from tests.conftest import TEST_PASSWORD, auth_headers

API = settings.API_V1_STR
pytestmark = pytest.mark.asyncio


# --- Health ----------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/health", "/health/live"])
async def test_liveness(client: AsyncClient, path):
    r = await client.get(path)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_readiness_ok(client):
    r = await client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["checks"] == {"database": "ok"}


async def test_readiness_reports_database_down(client, monkeypatch):
    async def down() -> bool:
        return False

    monkeypatch.setattr("app.api.health.check_database", down)
    r = await client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["checks"]["database"] == "unavailable"


async def test_check_database_against_real_db():
    assert await database.check_database() is True


async def test_metrics_exposed_but_not_in_schema(client):
    assert (await client.get("/metrics")).status_code == 200
    schema = (await client.get("/openapi.json")).json()
    assert "/metrics" not in schema["paths"]


# --- Removed demo endpoints ---------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        f"{API}/",
        f"{API}/someone",
        f"{API}/getEnvironment",
        f"{API}/checkDBConnection",
        f"{API}/login/secure-data",
    ],
)
async def test_demo_endpoints_removed(client, path):
    r = await client.get(path)
    assert r.status_code in (401, 404, 405)
    assert "Welcome" not in r.text


# --- Errors --------------------------------------------------------------------------
async def test_not_found_is_problem_json(client):
    r = await client.get(f"{API}/does-not-exist/at-all")
    assert r.status_code == 404
    assert r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert body["status"] == 404
    assert body["title"] == "Not Found"
    assert body["instance"] == f"{API}/does-not-exist/at-all"


# --- Headers -------------------------------------------------------------------------
async def test_request_id_generated_and_security_headers(client):
    r = await client.get("/health")
    assert len(r.headers["x-request-id"]) == 32
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in r.headers["content-security-policy"]


async def test_request_id_propagated(client):
    r = await client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"


async def test_invalid_request_id_replaced(client):
    r = await client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert r.headers["x-request-id"] != "bad id with spaces"


async def test_docs_have_no_strict_csp(client):
    r = await client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers


async def test_cors_preflight(client):
    r = await client.options(
        f"{API}/todos/",
        headers={
            "Origin": settings.FRONTEND_HOST,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == settings.FRONTEND_HOST


# --- Rate limiting -------------------------------------------------------------------
async def test_login_rate_limit(client, normal_user):
    limiter.enabled = True
    limiter.reset()
    try:
        statuses = [
            (
                await client.post(
                    f"{API}/login/access-token",
                    data={"username": normal_user.email, "password": TEST_PASSWORD},
                )
            ).status_code
            for _ in range(6)
        ]
    finally:
        limiter.enabled = False
        limiter.reset()
    assert statuses[:5] == [200] * 5
    assert statuses[5] == 429


# --- Lifespan ------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("environment", "seeds"), [("local", True), ("production", False)]
)
async def test_lifespan_seeds_only_locally(monkeypatch, environment, seeds):
    from app import main

    calls: list[str] = []

    async def fake_init() -> None:
        calls.append("init")
        raise RuntimeError("seeding failures must not stop startup")

    monkeypatch.setattr(settings, "ENVIRONMENT", environment)
    monkeypatch.setattr(main.initial_data, "init", fake_init)
    async with main.lifespan(main.app):
        pass
    assert (calls == ["init"]) is seeds


# --- Regressions found by Schemathesis fuzzing ------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        f"{API}/users/?page=9223372036854775808",
        f"{API}/activities/?page=278382712165431424",
        f"{API}/users/?size=100000",
        f"{API}/todos/?skip=99999999999999999999",
    ],
)
async def test_out_of_range_pagination_is_422_not_500(client, super_user, path):
    r = await client.get(path, headers=auth_headers(super_user))
    assert r.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("patch", "/users/me", {"email": None}),
        ("patch", "/users/{self}", {"role": None}),
        ("patch", "/users/{self}", {"is_active": None}),
        ("patch", "/todos/{todo}", {"title": None}),
        ("patch", "/todos/{todo}", {"status": None}),
    ],
)
async def test_explicit_null_on_required_field_is_422(
    client, super_user, method, path, payload
):
    headers = auth_headers(super_user)
    todo = (
        await client.post(f"{API}/todos/", headers=headers, json={"title": "t"})
    ).json()
    url = API + path.format(self=super_user.id, todo=todo["id"])
    r = await client.request(method, url, headers=headers, json=payload)
    assert r.status_code == 422


async def test_nullable_fields_can_be_cleared(client, normal_user):
    headers = auth_headers(normal_user)
    todo = (
        await client.post(
            f"{API}/todos/", headers=headers, json={"title": "t", "description": "d"}
        )
    ).json()
    r = await client.patch(
        f"{API}/todos/{todo['id']}", headers=headers, json={"description": None}
    )
    assert r.status_code == 200
    assert r.json()["description"] is None
