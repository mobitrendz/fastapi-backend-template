"""NUL (0x00) and unpaired surrogates cannot be stored as PostgreSQL text, so
client input containing them must be rejected (or sanitised), never cause a 500."""

import json

import pytest
from sqlmodel import select

from app.core.config import settings
from app.models.activity import UserActivity
from tests.conftest import TEST_PASSWORD, auth_headers

API = settings.API_V1_STR
NUL = "\x00"
BAD = f"a{NUL}b"
NEW_USER = {"email": "new@example.com", "password": TEST_PASSWORD}
pytestmark = pytest.mark.asyncio


def assert_rejected(response, field):
    assert response.status_code == 422, response.text
    assert response.headers["content-type"] == "application/problem+json"
    assert field in [error["loc"][-1] for error in response.json()["detail"]]


@pytest.mark.parametrize("field", ["full_name", "email"])
async def test_signup_rejects_nul(client, field):
    body = {"email": "new@example.com", "password": TEST_PASSWORD, field: BAD}
    if field == "email":
        body[field] = f"a{NUL}b@example.com"
    r = await client.post(f"{API}/login/signup", json=body)
    assert_rejected(r, field)


async def test_user_create_and_update_reject_nul(client, super_user, normal_user):
    admin = auth_headers(super_user)
    body = {"email": "new@example.com", "password": TEST_PASSWORD, "full_name": BAD}
    assert_rejected(
        await client.post(f"{API}/users/", headers=admin, json=body), "full_name"
    )
    for url, headers in (
        (f"{API}/users/{normal_user.id}", admin),
        (f"{API}/users/me", auth_headers(normal_user)),
    ):
        r = await client.patch(url, headers=headers, json={"full_name": BAD})
        assert_rejected(r, "full_name")


@pytest.mark.parametrize("field", ["title", "description"])
async def test_todo_create_and_update_reject_nul(client, normal_user, field):
    headers = auth_headers(normal_user)
    url = f"{API}/todos/"
    r = await client.post(url, headers=headers, json={"title": "ok", field: BAD})
    assert_rejected(r, field)

    created = await client.post(url, headers=headers, json={"title": "ok"})
    r = await client.patch(
        f"{url}{created.json()['id']}", headers=headers, json={field: BAD}
    )
    assert_rejected(r, field)


async def test_query_filters_reject_nul(client, super_user):
    headers = auth_headers(super_user)
    r = await client.get(f"{API}/users/", headers=headers, params={"email": BAD})
    assert_rejected(r, "email")
    r = await client.get(
        f"{API}/admin/dashboard/logs", headers=headers, params={"level": BAD}
    )
    assert_rejected(r, "level")


async def test_login_with_nul_username_is_invalid_credentials(client):
    r = await client.post(
        f"{API}/login/access-token",
        data={"username": f"a{NUL}@example.com", "password": TEST_PASSWORD},
    )
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "Incorrect email or password"


async def test_nul_in_path_is_still_audited(client, session, normal_user):
    r = await client.get(f"{API}/todos/%00", headers=auth_headers(normal_user))
    assert r.status_code == 422
    paths = (await session.execute(select(UserActivity.path))).scalars().all()
    assert f"{API}/todos/\\x00" in paths


async def test_other_control_characters_are_still_accepted(client, normal_user):
    text = "line one\nline two\t✅"
    r = await client.post(
        f"{API}/todos/",
        headers=auth_headers(normal_user),
        json={"title": "ok", "description": text},
    )
    assert r.status_code == 201, r.text
    assert r.json()["description"] == text


async def send_raw(client, method, url, body, headers=None):
    """Send JSON with ``\\udxxx`` escapes; ``json=`` cannot encode surrogates."""
    return await client.request(
        method,
        url,
        content=json.dumps(body),
        headers={**(headers or {}), "Content-Type": "application/json"},
    )


# Code points, because Ruff (PT014) treats literal lone surrogates as duplicates.
@pytest.mark.parametrize("code_point", [0xD800, 0xDC00], ids=["high", "low"])
@pytest.mark.parametrize(
    ("method", "path", "body", "field"),
    [
        ("POST", "/todos/", {"title": "?"}, "title"),
        ("POST", "/todos/", {"title": "ok", "description": "?"}, "description"),
        ("POST", "/login/signup", {**NEW_USER, "full_name": "?"}, "full_name"),
        ("POST", "/login/signup", {**NEW_USER, "password": "password?"}, "password"),
        ("POST", "/login/signup", {**NEW_USER, "email": "a?@example.com"}, "email"),
        ("PATCH", "/users/me", {"full_name": "?"}, "full_name"),
        ("POST", "/login/refresh-token", {"refresh_token": "?"}, "refresh_token"),
        ("POST", "/login/password-recovery", {"email": "a?@example.com"}, "email"),
        (
            "POST",
            "/login/reset-password",
            {"token": "?", "new_password": TEST_PASSWORD},
            "token",
        ),
        (
            "PATCH",
            "/users/password",
            {"current_password": "password?", "new_password": TEST_PASSWORD},
            "current_password",
        ),
        (
            "PATCH",
            "/users/password",
            {"current_password": TEST_PASSWORD, "new_password": "password?"},
            "new_password",
        ),
    ],
)
async def test_json_bodies_reject_surrogates(
    client, normal_user, code_point, method, path, body, field
):
    body = {key: value.replace("?", chr(code_point)) for key, value in body.items()}
    r = await send_raw(client, method, f"{API}{path}", body, auth_headers(normal_user))
    assert_rejected(r, field)


@pytest.mark.parametrize(
    "body",
    [
        {"bad\ud800key": "\udc00"},  # missing "title": the whole body is echoed
        ["\ud800", {"nested\udc00": ["\ud800"]}],  # not an object at all
        "\ud800",
    ],
)
async def test_validation_errors_can_echo_surrogates(client, normal_user, body):
    r = await send_raw(client, "POST", f"{API}/todos/", body, auth_headers(normal_user))
    assert r.status_code == 422, r.text
    assert "�" in r.text


async def test_surrogate_pairs_are_valid_text(client, normal_user):
    """An escaped pair (how JSON may encode emoji) is one ordinary character."""
    r = await send_raw(
        client,
        "POST",
        f"{API}/todos/",
        {"title": "😀"},
        auth_headers(normal_user),
    )
    assert r.status_code == 201, r.text
    assert r.json()["title"] == "\U0001f600"
