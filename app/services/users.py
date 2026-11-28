"""User management and the RBAC policy that governs it.

Policy summary
--------------
- SUPER: may view and manage every user, including roles.
- ADMIN: may view everyone except SUPER users, and manage (create, update,
  deactivate, delete) regular USERs only. Cannot assign roles other than USER.
- USER: may view and edit only their own profile (name, email).
- Only SUPER users can change their own role or active status.
- Nobody can delete their own account through the API.
"""

import uuid

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from sqlmodel.sql.expression import SelectOfScalar

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.crud import user as user_crud
from app.models.user import (
    User,
    UserCreate,
    UserRole,
    UserUpdate,
    UserUpdateMe,
)

NOT_ENOUGH_PERMISSIONS = "Not enough permissions"


# --- Policy ------------------------------------------------------------------
def can_view(actor: User, target: User) -> bool:
    if actor.role == UserRole.SUPER or actor.id == target.id:
        return True
    return actor.role == UserRole.ADMIN and target.role != UserRole.SUPER


def can_manage(actor: User, target: User) -> bool:
    """May ``actor`` modify or delete ``target`` (other than themselves)?"""
    if actor.role == UserRole.SUPER:
        return True
    return actor.role == UserRole.ADMIN and target.role == UserRole.USER


# --- Queries -----------------------------------------------------------------
def list_users_query(actor: User, email: str | None = None) -> SelectOfScalar[User]:
    statement = select(User).order_by(User.email)
    if actor.role == UserRole.ADMIN:
        statement = statement.where(User.role != UserRole.SUPER)
    if email:
        statement = statement.where(func.lower(User.email) == email.strip().lower())
    return statement


async def get_visible_user(
    *, session: AsyncSession, actor: User, user_id: uuid.UUID
) -> User:
    user = await user_crud.get_user_by_id(session=session, id=user_id)
    if user is None:
        raise NotFoundError("User not found")
    if not can_view(actor, user):
        raise PermissionDeniedError(NOT_ENOUGH_PERMISSIONS)
    return user


# --- Commands ----------------------------------------------------------------
async def _ensure_email_available(
    *, session: AsyncSession, email: str, exclude_id: uuid.UUID | None = None
) -> None:
    existing = await user_crud.get_user_by_email(session=session, email=email)
    if existing is not None and existing.id != exclude_id:
        raise ConflictError("User with this email already exists")


async def create_user(*, session: AsyncSession, actor: User, data: UserCreate) -> User:
    if actor.role == UserRole.ADMIN and data.role != UserRole.USER:
        raise PermissionDeniedError("Admins can only create regular users.")
    await _ensure_email_available(session=session, email=data.email)
    return await user_crud.create_user(session=session, user_create=data)


async def register(*, session: AsyncSession, data: UserCreate) -> User:
    await _ensure_email_available(session=session, email=data.email)
    return await user_crud.create_user(session=session, user_create=data)


async def update_me(*, session: AsyncSession, actor: User, data: UserUpdateMe) -> User:
    if data.email is not None:
        await _ensure_email_available(
            session=session, email=data.email, exclude_id=actor.id
        )
    update = UserUpdate.model_validate(data.model_dump(exclude_unset=True))
    return await user_crud.update_user(session=session, user=actor, user_update=update)


async def update_user(
    *, session: AsyncSession, actor: User, user_id: uuid.UUID, data: UserUpdate
) -> User:
    target = await user_crud.get_user_by_id(session=session, id=user_id)
    if target is None:
        raise NotFoundError("User not found")

    changes_status = data.role is not None or data.is_active is not None
    if actor.id == target.id:
        if changes_status and actor.role != UserRole.SUPER:
            raise PermissionDeniedError("Cannot change your own role or active status")
    elif not can_manage(actor, target):
        if actor.role == UserRole.ADMIN:
            raise PermissionDeniedError("Admins can only manage regular users.")
        raise PermissionDeniedError(NOT_ENOUGH_PERMISSIONS)

    role_changes = data.role is not None and data.role != target.role
    if role_changes and actor.role != UserRole.SUPER:
        raise PermissionDeniedError("Only SUPER users can modify roles.")

    if actor.role not in (UserRole.SUPER, UserRole.ADMIN):
        # Mass-assignment protection for regular users editing themselves.
        data = UserUpdate.model_validate(
            UserUpdateMe.model_validate(data.model_dump(exclude_unset=True)).model_dump(
                exclude_unset=True
            )
        )

    if data.email is not None:
        await _ensure_email_available(
            session=session, email=data.email, exclude_id=target.id
        )

    revoke = (data.is_active is False and target.is_active) or (
        data.role is not None and data.role != target.role
    )
    if revoke:
        # Deactivation and role changes take effect immediately.
        target.token_version += 1
    return await user_crud.update_user(session=session, user=target, user_update=data)


async def delete_user(
    *, session: AsyncSession, actor: User, user_id: uuid.UUID
) -> None:
    target = await user_crud.get_user_by_id(session=session, id=user_id)
    if target is None:
        raise NotFoundError("User not found")
    if target.id == actor.id:
        raise PermissionDeniedError("You cannot delete your own account.")
    if not can_manage(actor, target):
        if actor.role == UserRole.ADMIN:
            raise PermissionDeniedError("Admins can only delete regular users.")
        raise PermissionDeniedError(NOT_ENOUGH_PERMISSIONS)
    await user_crud.delete_user(session=session, user=target)
