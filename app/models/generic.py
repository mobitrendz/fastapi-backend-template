from typing import Any

from pydantic import EmailStr, Field
from sqlmodel import SQLModel

from app.models.validators import TextInputModel


class Message(SQLModel):
    message: str = Field(..., description="A human-readable success or status message")


class ProblemDetail(SQLModel):
    """RFC 9457 error response (media type ``application/problem+json``)."""

    type: str = Field(
        default="about:blank", description="URI identifying the problem type"
    )
    title: str = Field(..., description="Short summary of the problem type")
    status: int = Field(..., description="HTTP status code")
    detail: str | list[dict[str, Any]] = Field(
        ...,
        description="Explanation for UI display. For 422 errors, the list of field errors.",
    )
    instance: str | None = Field(default=None, description="Request path")


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    refresh_token: str | None = None
    expires_in: int | None = Field(
        default=None, description="Access token lifetime in seconds"
    )


class RefreshTokenRequest(TextInputModel):
    refresh_token: str


class PasswordRecoveryRequest(TextInputModel):
    email: EmailStr


class NewPassword(TextInputModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class HealthStatus(SQLModel):
    status: str
    checks: dict[str, str] = Field(default_factory=dict)
