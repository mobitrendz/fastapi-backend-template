import re
from datetime import timedelta

import pytest
from httpx import AsyncClient

from app.core import security
from app.core.config import settings
from app.models.user import UserRole
from tests.conftest import TEST_PASSWORD, Outbox, auth_headers

API = settings.API_V1_STR
pytestmark = pytest.mark.asyncio


async def login(client: AsyncClient, email: str, password: str = TEST_PASSWORD):
    return await client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )


# --- Login -----------------------------------------------------------------------
async def test_login_returns_access_and_refresh_tokens(client, normal_user):
    r = await login(client, normal_user.email)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    access = security.decode_token(body["access_token"], security.TokenType.ACCESS)
    assert access["sub"] == str(normal_user.id)
    assert access["iss"] == settings.jwt_issuer
    assert access["aud"] == settings.jwt_audience
    security.decode_token(body["refresh_token"], security.TokenType.REFRESH)


async def test_login_is_case_insensitive_on_email(client, make_user):
    await make_user(email="Mixed.Case@Example.com")
    r = await login(client, "MIXED.case@example.COM")
    assert r.status_code == 200


@pytest.mark.usefixtures("normal_user")  # creates user1@example.com
@pytest.mark.parametrize("email", ["nobody@example.com", "user1@example.com"])
async def test_login_wrong_credentials_same_message(client, email):
    r = await login(client, email, "wrong-password")
    assert r.status_code == 400
    assert r.json()["detail"] == "Incorrect email or password"


async def test_login_inactive_user(client, make_user):
    user = await make_user(is_active=False)
    r = await login(client, user.email)
    assert r.status_code == 400
    assert r.json()["detail"] == "Inactive user"


async def test_account_locks_after_repeated_failures(client, normal_user, session):
    for _ in range(settings.MAX_FAILED_LOGIN_ATTEMPTS):
        assert (
            await login(client, normal_user.email, "bad-password")
        ).status_code == 400

    r = await login(client, normal_user.email)  # correct password, but locked
    assert r.status_code == 423

    # Lock expires
    await session.refresh(normal_user)
    normal_user.locked_until = normal_user.locked_until - timedelta(hours=1)
    session.add(normal_user)
    await session.commit()
    assert (await login(client, normal_user.email)).status_code == 200


async def test_successful_login_resets_failed_attempts(client, normal_user, session):
    await login(client, normal_user.email, "bad-password")
    await login(client, normal_user.email)
    await session.refresh(normal_user)
    assert normal_user.failed_login_attempts == 0


# --- Token handling --------------------------------------------------------------
async def test_current_user(client, normal_user):
    r = await client.get(f"{API}/login/current-user", headers=auth_headers(normal_user))
    assert r.status_code == 200
    assert r.json()["email"] == normal_user.email
    assert "hashed_password" not in r.json()
    assert "token_version" not in r.json()


async def test_missing_token_is_401(client):
    r = await client.get(f"{API}/login/current-user")
    assert r.status_code == 401


@pytest.mark.parametrize(
    "make_token",
    [
        lambda u: security.create_refresh_token(str(u.id), u.token_version),
        lambda u: security.create_password_reset_token(str(u.id), u.token_version),
        lambda u: security.create_access_token(
            str(u.id), u.token_version, timedelta(seconds=-1)
        ),
        lambda u: security.create_access_token(str(u.id), u.token_version + 1),
        lambda u: "not-a-jwt",
    ],
    ids=["refresh-as-access", "reset-as-access", "expired", "stale-version", "garbage"],
)
async def test_invalid_access_tokens_rejected(client, normal_user, make_token):
    token = make_token(normal_user)
    r = await client.get(
        f"{API}/login/current-user", headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_token_for_deleted_user_rejected(client, normal_user, session):
    headers = auth_headers(normal_user)
    await session.delete(normal_user)
    await session.commit()
    r = await client.get(f"{API}/login/current-user", headers=headers)
    assert r.status_code == 401


async def test_refresh_token_flow(client, normal_user):
    tokens = (await login(client, normal_user.email)).json()
    r = await client.post(
        f"{API}/login/refresh-token", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 200
    new_access = r.json()["access_token"]
    me = await client.get(
        f"{API}/login/current-user", headers={"Authorization": f"Bearer {new_access}"}
    )
    assert me.status_code == 200


async def test_access_token_cannot_be_used_to_refresh(client, normal_user):
    tokens = (await login(client, normal_user.email)).json()
    r = await client.post(
        f"{API}/login/refresh-token", json={"refresh_token": tokens["access_token"]}
    )
    assert r.status_code == 401


async def test_refresh_rejected_for_inactive_user(client, normal_user, session):
    tokens = (await login(client, normal_user.email)).json()
    normal_user.is_active = False
    session.add(normal_user)
    await session.commit()
    r = await client.post(
        f"{API}/login/refresh-token", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 401


async def test_logout_revokes_all_tokens(client, normal_user):
    tokens = (await login(client, normal_user.email)).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (
        await client.post(f"{API}/login/logout", headers=headers)
    ).status_code == 200

    assert (
        await client.get(f"{API}/login/current-user", headers=headers)
    ).status_code == 401
    r = await client.post(
        f"{API}/login/refresh-token", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 401


# --- Signup ----------------------------------------------------------------------
async def test_signup_creates_regular_user(client):
    r = await client.post(
        f"{API}/login/signup",
        json={
            "email": "New@Example.com",
            "password": TEST_PASSWORD,
            "full_name": "New",
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@example.com"
    assert body["role"] == UserRole.USER


async def test_signup_ignores_role_field(client):
    r = await client.post(
        f"{API}/login/signup",
        json={
            "email": "sneaky@example.com",
            "password": TEST_PASSWORD,
            "role": "super",
        },
    )
    assert r.status_code == 201
    assert r.json()["role"] == UserRole.USER


async def test_signup_duplicate_email_case_insensitive(client, normal_user):
    r = await client.post(
        f"{API}/login/signup",
        json={"email": normal_user.email.upper(), "password": TEST_PASSWORD},
    )
    assert r.status_code == 409


async def test_signup_validation_error_is_problem_json(client):
    r = await client.post(f"{API}/login/signup", json={"email": "bad", "password": "x"})
    assert r.status_code == 422
    assert r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert body["status"] == 422
    assert isinstance(body["detail"], list)


# --- Password recovery & reset ---------------------------------------------------
def _token_from(email_html: str) -> str:
    match = re.search(r"reset-password\?token=([\w\-.]+)", email_html)
    assert match, "reset link not found in email"
    return match.group(1)


async def test_password_recovery_sends_reset_email(client, normal_user, outbox: Outbox):
    r = await client.post(
        f"{API}/login/password-recovery", json={"email": normal_user.email}
    )
    assert r.status_code == 200
    mail = outbox.last()
    assert mail["to"] == normal_user.email
    assert "Password recovery" in mail["subject"]
    _token_from(mail["html"])


async def test_password_recovery_unknown_email_same_response(client, outbox: Outbox):
    r = await client.post(
        f"{API}/login/password-recovery", json={"email": "ghost@example.com"}
    )
    assert r.status_code == 200
    assert "If that email is registered" in r.json()["message"]
    assert outbox.messages == []


async def test_reset_password_end_to_end(client, normal_user, outbox: Outbox):
    old_headers = auth_headers(normal_user)
    await client.post(
        f"{API}/login/password-recovery", json={"email": normal_user.email}
    )
    token = _token_from(outbox.last()["html"])

    new_password = "An0ther-Str0ng-Pass"
    r = await client.post(
        f"{API}/login/reset-password",
        json={"token": token, "new_password": new_password},
    )
    assert r.status_code == 200

    assert (await login(client, normal_user.email, new_password)).status_code == 200
    assert (await login(client, normal_user.email)).status_code == 400
    # Existing sessions are signed out, and the reset token is single-use.
    r = await client.get(f"{API}/login/current-user", headers=old_headers)
    assert r.status_code == 401
    r = await client.post(
        f"{API}/login/reset-password",
        json={"token": token, "new_password": "Yet-An0ther-1"},
    )
    assert r.status_code == 400


async def test_reset_password_rejects_access_token(client, normal_user):
    token = security.create_access_token(str(normal_user.id), normal_user.token_version)
    r = await client.post(
        f"{API}/login/reset-password",
        json={"token": token, "new_password": "Whatever-123"},
    )
    assert r.status_code == 400


async def test_reset_password_cannot_reuse_current_password(client, normal_user):
    token = security.create_password_reset_token(
        str(normal_user.id), normal_user.token_version
    )
    r = await client.post(
        f"{API}/login/reset-password",
        json={"token": token, "new_password": TEST_PASSWORD},
    )
    assert r.status_code == 400
    assert "recent passwords" in r.json()["detail"]


async def test_reset_password_inactive_user(client, make_user):
    user = await make_user(is_active=False)
    token = security.create_password_reset_token(str(user.id), user.token_version)
    r = await client.post(
        f"{API}/login/reset-password",
        json={"token": token, "new_password": "Whatever-123"},
    )
    assert r.status_code == 400


async def test_password_recovery_skips_inactive_user(client, make_user, outbox: Outbox):
    user = await make_user(is_active=False)
    await client.post(f"{API}/login/password-recovery", json={"email": user.email})
    assert outbox.messages == []


async def test_signup_email_is_trimmed_and_lowercased(client, make_user):
    await make_user(UserRole.USER, email="dup@example.com")
    r = await client.post(
        f"{API}/login/signup",
        json={"email": " DUP@example.com ", "password": TEST_PASSWORD},
    )
    assert r.status_code == 409
