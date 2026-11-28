"""Atomic data access for users. No authorization or HTTP concerns here."""

import uuid
from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.security import hash_password
from app.models.user import (
    PasswordHistoriesPublic,
    PasswordHistory,
    User,
    UserCreate,
    UserUpdate,
)
from app.models.validators import NUL


async def create_user(*, session: AsyncSession, user_create: UserCreate) -> User:
    user = User.model_validate(
        user_create, update={"hashed_password": hash_password(user_create.password)}
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def get_user_by_id(*, session: AsyncSession, id: uuid.UUID) -> User | None:
    return await session.get(User, id)


async def get_user_by_email(*, session: AsyncSession, email: str) -> User | None:
    if NUL in email:  # cannot be stored, so cannot match (e.g. the login form)
        return None
    statement = select(User).where(func.lower(User.email) == email.strip().lower())
    result = await session.execute(statement)
    return result.scalars().first()


async def update_user(
    *, session: AsyncSession, user: User, user_update: UserUpdate
) -> User:
    user.sqlmodel_update(user_update.model_dump(exclude_unset=True))
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def delete_user(*, session: AsyncSession, user: User) -> None:
    await session.delete(user)
    await session.commit()


async def save(*, session: AsyncSession, user: User) -> User:
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def set_password(*, session: AsyncSession, user: User, new_password: str) -> User:
    """Archive the current hash, store the new one and revoke existing tokens."""
    session.add(PasswordHistory(user_id=user.id, hashed_password=user.hashed_password))
    user.hashed_password = hash_password(new_password)
    user.token_version += 1
    user.failed_login_attempts = 0
    user.locked_until = None
    return await save(session=session, user=user)


async def get_recent_password_hashes(
    *, session: AsyncSession, user_id: uuid.UUID, limit: int
) -> list[str]:
    statement = (
        select(PasswordHistory.hashed_password)
        .where(PasswordHistory.user_id == user_id)
        .order_by(cast(Any, PasswordHistory.created_at).desc())
        .limit(limit)
    )
    result = await session.execute(statement)
    return list(result.scalars().all())


async def get_password_history(
    *, session: AsyncSession, user_id: uuid.UUID, limit: int = 5
) -> PasswordHistoriesPublic:
    statement = (
        select(PasswordHistory)
        .where(PasswordHistory.user_id == user_id)
        .order_by(cast(Any, PasswordHistory.created_at).desc())
        .limit(limit)
    )
    result = await session.execute(statement)
    history = result.scalars().all()
    return PasswordHistoriesPublic.model_validate(
        {"data": list(history), "count": len(history)}
    )
