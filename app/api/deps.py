"""Authentication and role-based access dependencies."""

from typing import Annotated

import structlog
from fastapi import Depends, Request

from app.core.exceptions import BadRequestError, PermissionDeniedError
from app.core.security import TokenDependency, TokenType
from app.db.database import SessionDependency
from app.models.user import User, UserRole
from app.services import auth as auth_service


async def get_current_user(
    request: Request, session: SessionDependency, token: TokenDependency
) -> User:
    user = await auth_service.get_user_from_token(
        session=session, token=token, expected_type=TokenType.ACCESS
    )
    if not user.is_active:
        raise BadRequestError("Inactive user")

    # Used by the activity logger, the error logger and log lines.
    request.state.user = user
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return user


class RoleChecker:
    def __init__(self, allowed_roles: list[UserRole]):
        self.allowed_roles = allowed_roles

    def __call__(
        self, current_user: Annotated[User, Depends(get_current_user)]
    ) -> User:
        if current_user.role not in self.allowed_roles:
            raise PermissionDeniedError("You do not have the necessary permissions.")
        return current_user


CurrentUser = Annotated[User, Depends(get_current_user)]

AllowSuper = Annotated[User, Depends(RoleChecker([UserRole.SUPER]))]
AllowAdmin = Annotated[User, Depends(RoleChecker([UserRole.ADMIN]))]
AllowUser = Annotated[User, Depends(RoleChecker([UserRole.USER]))]
AllowAdminAndUser = Annotated[
    User, Depends(RoleChecker([UserRole.ADMIN, UserRole.USER]))
]
AllowSuperOrAdmin = Annotated[
    User, Depends(RoleChecker([UserRole.SUPER, UserRole.ADMIN]))
]
AllowAnyRole = Annotated[
    User, Depends(RoleChecker([UserRole.SUPER, UserRole.ADMIN, UserRole.USER]))
]
