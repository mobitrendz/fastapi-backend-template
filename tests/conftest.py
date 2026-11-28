"""Test fixtures.

- One PostgreSQL 18 container per session (Testcontainers).
- The schema is built by running the real Alembic migrations, so migrations
  are tested on every run.
- Every test starts from empty tables.
- Outgoing email is captured instead of sent.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable, Coroutine, Generator
from dataclasses import dataclass, field
from typing import Any

import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from testcontainers.postgres import PostgresContainer

from alembic import command
from app.core import email as email_utils
from app.core import security
from app.crud import user as user_crud
from app.db import database
from app.db.database import get_session
from app.main import app
from app.models.user import User, UserCreate, UserRole

TEST_PASSWORD = "Str0ng-Passw0rd!"
TABLES = ("todo_list", "password_history", "user_activity", "system_log", '"user"')


@pytest.fixture(scope="session")
def postgres_url() -> Generator[str]:
    with PostgresContainer("postgres:18", driver="psycopg") as container:
        yield container.get_connection_url()


def alembic_config(url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.attributes["sqlalchemy.url"] = url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest_asyncio.fixture(scope="session", autouse=True)
async def engine(postgres_url: str) -> AsyncGenerator[AsyncEngine]:
    await asyncio.to_thread(command.upgrade, alembic_config(postgres_url), "head")

    test_engine = create_async_engine(postgres_url)
    # Code that opens its own sessions (middleware, error logger) uses these.
    database.engine = test_engine
    database.async_session_maker = async_sessionmaker(
        test_engine, expire_on_commit=False
    )
    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def clean_database(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
        )


@pytest_asyncio.fixture
async def session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession]:
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s


@pytest_asyncio.fixture
async def client(session: AsyncSession) -> AsyncGenerator[AsyncClient]:
    async def override_get_session() -> AsyncGenerator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_get_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


# --- Email capture -------------------------------------------------------------
@dataclass
class Outbox:
    messages: list[dict[str, str]] = field(default_factory=list)

    def last(self) -> dict[str, str]:
        assert self.messages, "no email was sent"
        return self.messages[-1]


@pytest.fixture(autouse=True)
def outbox(monkeypatch: pytest.MonkeyPatch) -> Outbox:
    box = Outbox()

    def fake_send_email(
        *, email_to: str, subject: str = "", html_content: str = ""
    ) -> None:
        box.messages.append({"to": email_to, "subject": subject, "html": html_content})

    monkeypatch.setattr(email_utils, "send_email", fake_send_email)
    return box


# --- Users & tokens ------------------------------------------------------------
UserFactory = Callable[..., Coroutine[Any, Any, User]]


@pytest.fixture
def make_user(session: AsyncSession) -> UserFactory:
    counter = {"n": 0}

    async def _make(
        role: UserRole = UserRole.USER,
        *,
        email: str | None = None,
        password: str = TEST_PASSWORD,
        is_active: bool = True,
        full_name: str | None = None,
    ) -> User:
        counter["n"] += 1
        return await user_crud.create_user(
            session=session,
            user_create=UserCreate(
                email=email or f"{role.value}{counter['n']}@example.com",
                password=password,
                full_name=full_name or f"{role.value.title()} {counter['n']}",
                role=role,
                is_active=is_active,
            ),
        )

    return _make


def auth_headers(user: User) -> dict[str, str]:
    token = security.create_access_token(str(user.id), user.token_version)
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def super_user(make_user: UserFactory) -> User:
    return await make_user(UserRole.SUPER)


@pytest_asyncio.fixture
async def admin_user(make_user: UserFactory) -> User:
    return await make_user(UserRole.ADMIN)


@pytest_asyncio.fixture
async def normal_user(make_user: UserFactory) -> User:
    return await make_user(UserRole.USER)
