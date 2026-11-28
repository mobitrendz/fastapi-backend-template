import uuid

import pytest

from app.core.config import settings
from app.models.user import UserRole
from tests.conftest import UserFactory, auth_headers

API = f"{settings.API_V1_STR}/todos"
pytestmark = pytest.mark.asyncio


async def create(client, user, **fields):
    r = await client.post(
        f"{API}/", headers=auth_headers(user), json={"title": "Task", **fields}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_crud_lifecycle(client, normal_user):
    headers = auth_headers(normal_user)
    todo = await create(client, normal_user, priority="high", description="desc")
    assert todo["status"] == "pending"
    assert todo["user_id"] == str(normal_user.id)

    r = await client.get(f"{API}/{todo['id']}", headers=headers)
    assert r.json()["title"] == "Task"

    r = await client.patch(
        f"{API}/{todo['id']}", headers=headers, json={"status": "completed"}
    )
    assert r.json()["status"] == "completed"
    assert r.json()["updated_at"] >= todo["updated_at"]

    assert (
        await client.delete(f"{API}/{todo['id']}", headers=headers)
    ).status_code == 200
    assert (await client.get(f"{API}/{todo['id']}", headers=headers)).status_code == 404


async def test_list_pagination_returns_total_count(client, normal_user):
    for i in range(5):
        await create(client, normal_user, title=f"t{i}")
    r = await client.get(
        f"{API}/", headers=auth_headers(normal_user), params={"limit": 2}
    )
    body = r.json()
    assert body["count"] == 5
    assert len(body["data"]) == 2
    r = await client.get(
        f"{API}/", headers=auth_headers(normal_user), params={"skip": 4, "limit": 2}
    )
    assert len(r.json()["data"]) == 1


async def test_list_limit_is_bounded(client, normal_user):
    r = await client.get(
        f"{API}/", headers=auth_headers(normal_user), params={"limit": 10_000}
    )
    assert r.status_code == 422


async def test_visibility_rules(client, make_user: UserFactory):
    sup = await make_user(UserRole.SUPER)
    adm = await make_user(UserRole.ADMIN)
    adm2 = await make_user(UserRole.ADMIN)
    usr = await make_user(UserRole.USER)
    usr2 = await make_user(UserRole.USER)
    ids = {
        u.email: (await create(client, u))["id"] for u in (sup, adm, adm2, usr, usr2)
    }

    async def visible(actor):
        r = await client.get(f"{API}/", headers=auth_headers(actor))
        return {t["id"] for t in r.json()["data"]}

    assert await visible(sup) == set(ids.values())
    assert await visible(adm) == {ids[adm.email], ids[usr.email], ids[usr2.email]}
    assert await visible(usr) == {ids[usr.email]}

    # By id: other users' todos look like they do not exist.
    assert (
        await client.get(f"{API}/{ids[usr2.email]}", headers=auth_headers(usr))
    ).status_code == 404
    assert (
        await client.get(f"{API}/{ids[adm2.email]}", headers=auth_headers(adm))
    ).status_code == 404
    assert (
        await client.get(f"{API}/{ids[usr.email]}", headers=auth_headers(adm))
    ).status_code == 200
    assert (
        await client.get(f"{API}/{ids[adm.email]}", headers=auth_headers(sup))
    ).status_code == 200


async def test_cannot_modify_others_todos(client, make_user: UserFactory):
    owner = await make_user(UserRole.USER)
    other = await make_user(UserRole.USER)
    todo = await create(client, owner)
    headers = auth_headers(other)
    assert (
        await client.patch(f"{API}/{todo['id']}", headers=headers, json={"title": "x"})
    ).status_code == 404
    assert (
        await client.delete(f"{API}/{todo['id']}", headers=headers)
    ).status_code == 404


async def test_unknown_todo(client, normal_user):
    r = await client.get(f"{API}/{uuid.uuid4()}", headers=auth_headers(normal_user))
    assert r.status_code == 404
    assert r.json()["detail"] == "ToDo not found"


async def test_requires_authentication(client):
    assert (await client.get(f"{API}/")).status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "x" * 256},
        {"title": "ok", "status": "unknown"},
        {"title": "ok", "priority": "urgent"},
        {"description": "missing title"},
    ],
)
async def test_validation(client, normal_user, payload):
    r = await client.post(f"{API}/", headers=auth_headers(normal_user), json=payload)
    assert r.status_code == 422
