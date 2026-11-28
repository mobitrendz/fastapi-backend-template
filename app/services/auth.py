"""Authentication flows: login, token refresh, logout and password management."""

import uuid
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import settings
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    LockedError,
)
from app.core.security import TokenType
from app.crud import user as user_crud
from app.models.generic import Token
from app.models.user import User

logger = structlog.get_logger(__name__)

INVALID_CREDENTIALS = "Incorrect email or password"


def issue_tokens(user: User) -> Token:
    return Token(
        access_token=security.create_access_token(str(user.id), user.token_version),
        refresh_token=security.create_refresh_token(str(user.id), user.token_version),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def _is_locked(user: User, now: datetime) -> bool:
    return user.locked_until is not None and user.locked_until > now


async def authenticate(*, session: AsyncSession, email: str, password: str) -> User:
    """Verify credentials, enforcing account lockout. Raises on failure."""
    now = datetime.now(UTC)
    user = await user_crud.get_user_by_email(session=session, email=email)

    if user is None:
        # Same cost as a real verification to avoid user enumeration by timing.
        security.verify_password(password, security.DUMMY_HASH)
        raise BadRequestError(INVALID_CREDENTIALS)

    if _is_locked(user, now):
        raise LockedError(
            "Account temporarily locked due to too many failed login attempts. "
            "Try again later or reset your password."
        )

    if not security.verify_password(password, user.hashed_password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(
                minutes=settings.ACCOUNT_LOCKOUT_MINUTES
            )
            user.failed_login_attempts = 0
            logger.warning("Account locked", user_id=str(user.id))
        await user_crud.save(session=session, user=user)
        raise BadRequestError(INVALID_CREDENTIALS)

    if not user.is_active:
        raise BadRequestError("Inactive user")

    changed = False
    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        changed = True
    if security.password_needs_rehash(user.hashed_password):
        user.hashed_password = security.hash_password(password)
        changed = True
    if changed:
        await user_crud.save(session=session, user=user)
    return user


async def get_user_from_token(
    *, session: AsyncSession, token: str, expected_type: TokenType
) -> User:
    payload = security.decode_token(token, expected_type)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError:
        raise AuthenticationError() from None

    user = await user_crud.get_user_by_id(session=session, id=user_id)
    if user is None or payload.get("ver") != user.token_version:
        raise AuthenticationError()
    return user


async def refresh(*, session: AsyncSession, refresh_token: str) -> Token:
    user = await get_user_from_token(
        session=session, token=refresh_token, expected_type=TokenType.REFRESH
    )
    if not user.is_active:
        raise AuthenticationError()
    return issue_tokens(user)


async def logout_everywhere(*, session: AsyncSession, user: User) -> None:
    """Revoke every access and refresh token issued to ``user``."""
    user.token_version += 1
    await user_crud.save(session=session, user=user)


async def _ensure_not_reused(
    *, session: AsyncSession, user: User, new_password: str
) -> None:
    previous = [user.hashed_password]
    if settings.PASSWORD_HISTORY_DEPTH > 0:
        previous += await user_crud.get_recent_password_hashes(
            session=session, user_id=user.id, limit=settings.PASSWORD_HISTORY_DEPTH
        )
    if any(security.verify_password(new_password, h) for h in previous):
        raise BadRequestError(
            "New password must be different from your recent passwords"
        )


async def change_password(
    *, session: AsyncSession, user: User, current_password: str, new_password: str
) -> None:
    if not security.verify_password(current_password, user.hashed_password):
        raise BadRequestError("Incorrect password")
    if current_password == new_password:
        raise BadRequestError("New password cannot be the same as the current one")
    await _ensure_not_reused(session=session, user=user, new_password=new_password)
    await user_crud.set_password(session=session, user=user, new_password=new_password)


async def create_password_reset(
    *, session: AsyncSession, email: str
) -> tuple[User, str] | None:
    """Return (user, reset token) for an active account, else None."""
    user = await user_crud.get_user_by_email(session=session, email=email)
    if user is None or not user.is_active:
        return None
    token = security.create_password_reset_token(str(user.id), user.token_version)
    return user, token


async def reset_password(
    *, session: AsyncSession, token: str, new_password: str
) -> None:
    try:
        user = await get_user_from_token(
            session=session, token=token, expected_type=TokenType.RESET
        )
    except AuthenticationError:
        raise BadRequestError("Invalid or expired password reset token") from None
    if not user.is_active:
        raise BadRequestError("Inactive user")
    await _ensure_not_reused(session=session, user=user, new_password=new_password)
    # Bumps token_version, which also makes this reset token single-use.
    await user_crud.set_password(session=session, user=user, new_password=new_password)
