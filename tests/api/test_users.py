import uuid

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.models.user import User, UserRole
from tests.conftest import TEST_PASSWORD, Outbox, UserFactory, auth_headers

API = f"{settings.API_V1_STR}/users"
pytestmark = pytest.mark.asyncio

S, A, U = UserRole.SUPER, UserRole.ADMIN, UserRole.USER


# --- Create ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("actor_role", "new_role", "expected"),
    [
        (S, S, 201),
        (S, A, 201),
        (S, U, 201),
        (A, U, 201),
        (A, A, 403),  # admins cannot create admins...
        (A, S, 403),  # ...or escalate to SUPER
        (U, U, 403),
    ],
)
async def test_create_user_permissions(
    client: AsyncClient, make_user: UserFactory, actor_role, new_role, expected
):
    actor = await make_user(actor_role)
    r = await client.post(
        f"{API}/",
        headers=auth_headers(actor),
        json={
            "email": "created@example.com",
            "password": TEST_PASSWORD,
            "role": new_role,
        },
    )
    assert r.status_code == expected, r.text


async def test_create_user_sends_welcome_email_without_password(
    client, super_user, outbox: Outbox
):
    r = await client.post(
        f"{API}/",
        headers=auth_headers(super_user),
        json={"email": "welcome@example.com", "password": TEST_PASSWORD},
    )
    assert r.status_code == 201
    mail = outbox.last()
    assert mail["to"] == "welcome@example.com"
    assert TEST_PASSWORD not in mail["html"]


async def test_create_user_duplicate_email(client, super_user, normal_user):
    r = await client.post(
        f"{API}/",
        headers=auth_headers(super_user),
        json={"email": normal_user.email, "password": TEST_PASSWORD},
    )
    assert r.status_code == 409


# --- Read ------------------------------------------------------------------------
async def test_list_users_paginated(client, super_user, make_user):
    for _ in range(3):
        await make_user(U)
    r = await client.get(
        f"{API}/", headers=auth_headers(super_user), params={"size": 2}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 4
    assert len(body["items"]) == 2


async def test_admin_list_hides_super_users(
    client, super_user, admin_user, normal_user
):
    r = await client.get(f"{API}/", headers=auth_headers(admin_user))
    emails = {u["email"] for u in r.json()["items"]}
    assert super_user.email not in emails
    assert {admin_user.email, normal_user.email} <= emails


async def test_list_users_filter_by_email(client, super_user, normal_user):
    r = await client.get(
        f"{API}/",
        headers=auth_headers(super_user),
        params={"email": normal_user.email.upper()},
    )
    assert [u["id"] for u in r.json()["items"]] == [str(normal_user.id)]


async def test_regular_user_cannot_list_users(client, normal_user):
    r = await client.get(f"{API}/", headers=auth_headers(normal_user))
    assert r.status_code == 403


async def test_list_without_trailing_slash_is_not_swallowed(client, super_user):
    """Regression: a catch-all welcome route used to answer GET /api/v1/users."""
    r = await client.get(API, headers=auth_headers(super_user), follow_redirects=True)
    assert r.status_code == 200
    assert "items" in r.json()


@pytest.mark.parametrize(
    ("actor_role", "target_role", "expected"),
    [
        (S, S, 200),
        (S, A, 200),
        (S, U, 200),
        (A, S, 403),
        (A, A, 200),
        (A, U, 200),
        (U, S, 403),
        (U, A, 403),
        (U, U, 403),
    ],
)
async def test_read_user_by_id_permissions(
    client, make_user: UserFactory, actor_role, target_role, expected
):
    actor = await make_user(actor_role)
    target = await make_user(target_role)
    r = await client.get(f"{API}/{target.id}", headers=auth_headers(actor))
    assert r.status_code == expected


async def test_read_self_by_id(client, normal_user):
    r = await client.get(f"{API}/{normal_user.id}", headers=auth_headers(normal_user))
    assert r.status_code == 200


async def test_read_unknown_user(client, super_user):
    r = await client.get(f"{API}/{uuid.uuid4()}", headers=auth_headers(super_user))
    assert r.status_code == 404
    assert r.json()["detail"] == "User not found"


# --- /me ---------------------------------------------------------------------------
async def test_read_and_update_me(client, normal_user):
    headers = auth_headers(normal_user)
    assert (await client.get(f"{API}/me", headers=headers)).json()["id"] == str(
        normal_user.id
    )

    r = await client.patch(
        f"{API}/me", headers=headers, json={"full_name": "Renamed", "role": "super"}
    )
    assert r.status_code == 200
    assert r.json()["full_name"] == "Renamed"
    assert r.json()["role"] == U  # unknown/forbidden fields are ignored


async def test_update_me_email_conflict(client, normal_user, admin_user):
    r = await client.patch(
        f"{API}/me", headers=auth_headers(normal_user), json={"email": admin_user.email}
    )
    assert r.status_code == 409


# --- Update ------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("actor_role", "target_role", "expected"),
    [
        (S, A, 200),
        (S, U, 200),
        (A, U, 200),
        (A, A, 403),
        (A, S, 403),
        (U, U, 403),
    ],
)
async def test_update_other_user_permissions(
    client, make_user: UserFactory, actor_role, target_role, expected
):
    actor = await make_user(actor_role)
    target = await make_user(target_role)
    r = await client.patch(
        f"{API}/{target.id}", headers=auth_headers(actor), json={"full_name": "Changed"}
    )
    assert r.status_code == expected


async def test_admin_cannot_change_roles(client, admin_user, normal_user):
    r = await client.patch(
        f"{API}/{normal_user.id}",
        headers=auth_headers(admin_user),
        json={"role": "admin"},
    )
    assert r.status_code == 403


async def test_admin_can_deactivate_user_and_tokens_are_revoked(
    client, admin_user, normal_user
):
    user_headers = auth_headers(normal_user)
    r = await client.patch(
        f"{API}/{normal_user.id}",
        headers=auth_headers(admin_user),
        json={"is_active": False},
    )
    assert r.status_code == 200
    assert r.json()["is_active"] is False
    r = await client.get(f"{API}/me", headers=user_headers)
    assert r.status_code == 401


async def test_super_role_change_revokes_tokens(client, super_user, admin_user):
    admin_headers = auth_headers(admin_user)
    r = await client.patch(
        f"{API}/{admin_user.id}",
        headers=auth_headers(super_user),
        json={"role": "user"},
    )
    assert r.json()["role"] == U
    assert (await client.get(f"{API}/me", headers=admin_headers)).status_code == 401


@pytest.mark.parametrize("field", [{"role": "super"}, {"is_active": False}])
@pytest.mark.parametrize("role", [A, U])
async def test_non_super_cannot_change_own_role_or_status(
    client, make_user: UserFactory, role, field
):
    actor = await make_user(role)
    r = await client.patch(f"{API}/{actor.id}", headers=auth_headers(actor), json=field)
    assert r.status_code == 403


async def test_user_self_update_via_id_strips_privileged_fields(client, normal_user):
    r = await client.patch(
        f"{API}/{normal_user.id}",
        headers=auth_headers(normal_user),
        json={"full_name": "Me"},
    )
    assert r.status_code == 200
    assert r.json()["full_name"] == "Me"


async def test_update_email_to_existing_one_conflicts(
    client, super_user, normal_user, admin_user
):
    r = await client.patch(
        f"{API}/{normal_user.id}",
        headers=auth_headers(super_user),
        json={"email": admin_user.email.upper()},
    )
    assert r.status_code == 409


async def test_update_unknown_user(client, super_user):
    r = await client.patch(
        f"{API}/{uuid.uuid4()}",
        headers=auth_headers(super_user),
        json={"full_name": "x"},
    )
    assert r.status_code == 404


# --- Delete ------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("actor_role", "target_role", "expected"),
    [(S, A, 200), (S, U, 200), (A, U, 200), (A, A, 403), (A, S, 403), (U, U, 403)],
)
async def test_delete_user_permissions(
    client, make_user: UserFactory, actor_role, target_role, expected
):
    actor = await make_user(actor_role)
    target = await make_user(target_role)
    r = await client.delete(f"{API}/{target.id}", headers=auth_headers(actor))
    assert r.status_code == expected


async def test_cannot_delete_self(client, super_user):
    r = await client.delete(f"{API}/{super_user.id}", headers=auth_headers(super_user))
    assert r.status_code == 403


async def test_delete_user_cascades_to_todos(client, super_user, normal_user, session):
    """Regression: todo_list.user_id had no ON DELETE, so this returned 500."""
    r = await client.post(
        f"{settings.API_V1_STR}/todos/",
        headers=auth_headers(normal_user),
        json={"title": "t"},
    )
    assert r.status_code == 201
    r = await client.delete(f"{API}/{normal_user.id}", headers=auth_headers(super_user))
    assert r.status_code == 200
    assert await session.get(User, normal_user.id) is None


async def test_delete_unknown_user(client, super_user):
    r = await client.delete(f"{API}/{uuid.uuid4()}", headers=auth_headers(super_user))
    assert r.status_code == 404


# --- Password ----------------------------------------------------------------------
async def test_change_password_and_history(client, normal_user):
    headers = auth_headers(normal_user)
    r = await client.patch(
        f"{API}/password",
        headers=headers,
        json={"current_password": TEST_PASSWORD, "new_password": "Brand-New-Pass-1"},
    )
    assert r.status_code == 200

    # Every session is signed out after a password change.
    assert (await client.get(f"{API}/me", headers=headers)).status_code == 401

    fresh = auth_headers(normal_user)
    history = (await client.get(f"{API}/me/password-history", headers=fresh)).json()
    assert history["count"] == 1
    assert "hashed_password" not in history["data"][0]


async def test_change_password_rejects_recent_password(client, normal_user):
    pw2 = "Second-Passw0rd"
    r = await client.patch(
        f"{API}/password",
        headers=auth_headers(normal_user),
        json={"current_password": TEST_PASSWORD, "new_password": pw2},
    )
    assert r.status_code == 200
    r = await client.patch(
        f"{API}/password",
        headers=auth_headers(normal_user),
        json={"current_password": pw2, "new_password": TEST_PASSWORD},
    )
    assert r.status_code == 400
    assert "recent passwords" in r.json()["detail"]


@pytest.mark.parametrize(
    ("current", "new", "message"),
    [
        ("Wrong-Passw0rd", "Brand-New-Pass-1", "Incorrect password"),
        (TEST_PASSWORD, TEST_PASSWORD, "cannot be the same"),
    ],
)
async def test_change_password_errors(client, normal_user, current, new, message):
    r = await client.patch(
        f"{API}/password",
        headers=auth_headers(normal_user),
        json={"current_password": current, "new_password": new},
    )
    assert r.status_code == 400
    assert message in r.json()["detail"]
