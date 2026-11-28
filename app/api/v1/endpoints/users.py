import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, status
from fastapi_pagination.ext.sqlmodel import apaginate
from pydantic import AfterValidator

from app.api.deps import AllowAnyRole, AllowSuperOrAdmin, CurrentUser
from app.core import email as email_utils
from app.crud import user as user_crud
from app.db.database import SessionDependency
from app.models.generic import Message
from app.models.pagination import Page
from app.models.user import (
    PasswordHistoriesPublic,
    UpdatePassword,
    UserCreate,
    UserPublic,
    UserUpdate,
    UserUpdateMe,
)
from app.models.validators import reject_unsupported_text
from app.services import auth as auth_service
from app.services import users as user_service

router = APIRouter()


@router.post("/", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def create_user(
    session: SessionDependency,
    current_user: AllowSuperOrAdmin,
    user_create: UserCreate,
    background_tasks: BackgroundTasks,
) -> UserPublic:
    """Create a user (SUPER: any role; ADMIN: regular users only)."""
    user = await user_service.create_user(
        session=session, actor=current_user, data=user_create
    )
    email_data = email_utils.generate_new_account_email(email_to=user.email)
    background_tasks.add_task(
        email_utils.send_email,
        email_to=user.email,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )
    return UserPublic.model_validate(user)


@router.get("/", response_model=Page[UserPublic])
async def read_users(
    session: SessionDependency,
    current_user: AllowSuperOrAdmin,
    email: Annotated[
        str | None,
        Query(description="Exact (case-insensitive) match"),
        AfterValidator(reject_unsupported_text),
    ] = None,
) -> Page[UserPublic]:
    """List users. ADMINs do not see SUPER users."""
    statement = user_service.list_users_query(current_user, email=email)
    return await apaginate(session, statement)  # type: ignore[arg-type,no-any-return]


@router.get("/me", response_model=UserPublic)
async def read_me(current_user: CurrentUser) -> UserPublic:
    return UserPublic.model_validate(current_user)


@router.patch("/me", response_model=UserPublic)
async def update_me(
    session: SessionDependency, current_user: CurrentUser, user_update: UserUpdateMe
) -> UserPublic:
    user = await user_service.update_me(
        session=session, actor=current_user, data=user_update
    )
    return UserPublic.model_validate(user)


@router.get("/me/password-history", response_model=PasswordHistoriesPublic)
async def read_password_history(
    session: SessionDependency, current_user: CurrentUser
) -> PasswordHistoriesPublic:
    """The last 5 password changes of the current user (timestamps only)."""
    return await user_crud.get_password_history(
        session=session, user_id=current_user.id
    )


@router.patch("/password", response_model=Message)
async def update_password(
    session: SessionDependency,
    body: UpdatePassword,
    current_user: CurrentUser,
) -> Message:
    """Change the current user's password. Signs out every session, so the
    client must log in again."""
    await auth_service.change_password(
        session=session,
        user=current_user,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return Message(message="Password updated successfully")


@router.get("/{id}", response_model=UserPublic)
async def read_user_by_id(
    session: SessionDependency, current_user: AllowAnyRole, id: uuid.UUID
) -> UserPublic:
    user = await user_service.get_visible_user(
        session=session, actor=current_user, user_id=id
    )
    return UserPublic.model_validate(user)


@router.patch("/{id}", response_model=UserPublic)
async def update_user(
    session: SessionDependency,
    current_user: AllowAnyRole,
    id: uuid.UUID,
    user_update: UserUpdate,
) -> UserPublic:
    user = await user_service.update_user(
        session=session, actor=current_user, user_id=id, data=user_update
    )
    return UserPublic.model_validate(user)


@router.delete("/{id}", response_model=Message)
async def delete_user(
    session: SessionDependency, current_user: AllowSuperOrAdmin, id: uuid.UUID
) -> Message:
    await user_service.delete_user(session=session, actor=current_user, user_id=id)
    return Message(message="User deleted successfully")
