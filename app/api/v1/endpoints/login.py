from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser
from app.core import email as email_utils
from app.core.limiter import limiter
from app.db.database import SessionDependency
from app.models.generic import (
    Message,
    NewPassword,
    PasswordRecoveryRequest,
    RefreshTokenRequest,
    Token,
)
from app.models.user import UserCreate, UserPublic, UserRegister, UserRole
from app.services import auth as auth_service
from app.services import users as user_service

router = APIRouter()


@router.post("/access-token", response_model=Token)
@limiter.limit("5/minute")
async def login_access_token(
    request: Request,  # noqa: ARG001  (required by the rate limiter)
    session: SessionDependency,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Token:
    """OAuth2 password flow. Returns an access token and a refresh token."""
    user = await auth_service.authenticate(
        session=session, email=form_data.username, password=form_data.password
    )
    return auth_service.issue_tokens(user)


@router.post("/refresh-token", response_model=Token)
@limiter.limit("30/minute")
async def refresh_access_token(
    request: Request,  # noqa: ARG001
    session: SessionDependency,
    body: RefreshTokenRequest,
) -> Token:
    """Exchange a valid refresh token for a new access/refresh token pair."""
    return await auth_service.refresh(session=session, refresh_token=body.refresh_token)


@router.post("/logout", response_model=Message)
async def logout(session: SessionDependency, current_user: CurrentUser) -> Message:
    """Revoke all access and refresh tokens of the current user (all devices)."""
    await auth_service.logout_everywhere(session=session, user=current_user)
    return Message(message="Logged out")


@router.get("/current-user", response_model=UserPublic)
async def get_current_user(current_user: CurrentUser) -> UserPublic:
    return UserPublic.model_validate(current_user)


@router.post("/signup", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register_user(
    request: Request,  # noqa: ARG001
    session: SessionDependency,
    user_in: UserRegister,
) -> UserPublic:
    """Public self-registration. New accounts always get the USER role."""
    user = await user_service.register(
        session=session,
        data=UserCreate(
            email=user_in.email,
            password=user_in.password,
            full_name=user_in.full_name,
            role=UserRole.USER,
            is_active=True,
        ),
    )
    return UserPublic.model_validate(user)


@router.post("/password-recovery", response_model=Message)
@limiter.limit("3/minute")
async def recover_password(
    request: Request,  # noqa: ARG001
    session: SessionDependency,
    body: PasswordRecoveryRequest,
    background_tasks: BackgroundTasks,
) -> Message:
    """Email a password-reset link. The response never reveals whether the
    address is registered."""
    result = await auth_service.create_password_reset(session=session, email=body.email)
    if result is not None:
        user, token = result
        email_data = email_utils.generate_reset_password_email(
            email_to=user.email, token=token
        )
        background_tasks.add_task(
            email_utils.send_email,
            email_to=user.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )
    return Message(
        message="If that email is registered, we sent a password recovery link"
    )


@router.post("/reset-password", response_model=Message)
@limiter.limit("5/minute")
async def reset_password(
    request: Request,  # noqa: ARG001
    session: SessionDependency,
    body: NewPassword,
) -> Message:
    """Set a new password using the token from the recovery email. The token is
    single-use, and every existing session is signed out."""
    await auth_service.reset_password(
        session=session, token=body.token, new_password=body.new_password
    )
    return Message(message="Password updated successfully")
