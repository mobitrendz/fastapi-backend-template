import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import ClassVar

from pydantic import EmailStr, field_validator
from sqlalchemy import DateTime, Index, column, func
from sqlmodel import Field, Relationship, SQLModel

from app.models.validators import TextInputModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def _normalize_email(value: str | None) -> str | None:
    return value.strip().lower() if isinstance(value, str) else value


def reject_explicit_null(value: object) -> object:
    """For PATCH models: omitting a field means "unchanged", but an explicit
    ``null`` for a NOT NULL column is a client error (422), not a 500."""
    if value is None:
        raise ValueError("This field may be omitted but not set to null")
    return value


class UserRole(StrEnum):
    SUPER = "super"  # System-level administrator
    ADMIN = "admin"  # Staff administrator: manages regular users
    USER = "user"  # End user


class EmailNormalizedModel(TextInputModel):
    """Lower-cases and trims ``email`` so lookups are case-insensitive."""

    @field_validator("email", mode="before", check_fields=False)
    @classmethod
    def _lower_email(cls, value: str | None) -> str | None:
        return _normalize_email(value)


class UserBase(EmailNormalizedModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = Field(default=True)
    role: UserRole = Field(default=UserRole.USER)


class UserCreate(UserBase):
    """Used by SUPER/ADMIN to create users."""

    password: str = Field(min_length=8, max_length=128)


class UserRegister(EmailNormalizedModel):
    """Public self-registration (always creates a USER)."""

    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserUpdateMe(EmailNormalizedModel):
    """Fields a user may change on their own profile."""

    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)

    _email_not_null = field_validator("email", mode="before")(reject_explicit_null)


class UserUpdate(UserUpdateMe):
    """Administrative update (SUPER/ADMIN); role changes are SUPER-only."""

    is_active: bool | None = Field(default=None)
    role: UserRole | None = Field(default=None)

    _flags_not_null = field_validator("is_active", "role", mode="before")(
        reject_explicit_null
    )


class UpdatePassword(TextInputModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class User(UserBase, table=True):
    __table_args__: ClassVar[tuple[Index, ...]] = (
        Index("ix_user_email_lower", func.lower(column("email")), unique=True),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    # Incremented to revoke every token issued to this user.
    token_version: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    failed_login_attempts: int = Field(
        default=0, sa_column_kwargs={"server_default": "0"}
    )
    locked_until: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    updated_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )
    password_history: list["PasswordHistory"] = Relationship(
        back_populates="user", cascade_delete=True
    )


class PasswordHistory(SQLModel, table=True):
    __tablename__: ClassVar[str] = "password_history"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    hashed_password: str
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )

    user: User = Relationship(back_populates="password_history")


class PasswordHistoryPublic(SQLModel):
    id: uuid.UUID
    created_at: datetime


class PasswordHistoriesPublic(SQLModel):
    data: list[PasswordHistoryPublic]
    count: int


class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int
