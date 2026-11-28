"""Password hashing and JWT handling.

Every token carries:
- ``typ``: ``access``, ``refresh`` or ``reset``. A token is only accepted where
  its type is expected, so a reset token can never be used as an access token.
- ``ver``: the user's ``token_version``. Bumping it (logout, password change,
  deactivation) revokes every outstanding token for that user.
- ``iss`` / ``aud`` / ``jti`` / ``iat`` / ``exp``: standard claims.
"""

import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.core.exceptions import AuthenticationError

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)
TokenDependency = Annotated[str, Depends(oauth2_scheme)]

password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=102400,
    parallelism=8,
    hash_len=32,
    salt_len=16,
)

# Hash produced with the *same* parameters as real hashes, so verifying against
# it for unknown emails takes the same time as a real verification.
DUMMY_HASH = password_hasher.hash(uuid.uuid4().hex)


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"
    RESET = "reset"


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty")
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(hashed_password, password)
    except (Argon2Error, InvalidHashError):
        return False


def password_needs_rehash(hashed_password: str) -> bool:
    """True when the hash was created with weaker/older Argon2 parameters."""
    try:
        return password_hasher.check_needs_rehash(hashed_password)
    except InvalidHashError:
        return True


def _create_token(
    *,
    subject: str,
    token_type: TokenType,
    token_version: int,
    expires_delta: timedelta,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": token_type.value,
        "ver": token_version,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "nbf": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(
    subject: str, token_version: int = 0, expires_delta: timedelta | None = None
) -> str:
    return _create_token(
        subject=subject,
        token_type=TokenType.ACCESS,
        token_version=token_version,
        expires_delta=expires_delta
        or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(
    subject: str, token_version: int = 0, expires_delta: timedelta | None = None
) -> str:
    return _create_token(
        subject=subject,
        token_type=TokenType.REFRESH,
        token_version=token_version,
        expires_delta=expires_delta
        or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def create_password_reset_token(subject: str, token_version: int = 0) -> str:
    return _create_token(
        subject=subject,
        token_type=TokenType.RESET,
        token_version=token_version,
        expires_delta=timedelta(hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS),
    )


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    """Validate signature, standard claims and token type, or raise 401."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "typ", "ver"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Token expired") from None
    except jwt.PyJWTError:
        raise AuthenticationError() from None

    if payload.get("typ") != expected_type.value:
        raise AuthenticationError()
    return payload
