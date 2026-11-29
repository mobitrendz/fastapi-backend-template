"""Application settings loaded from environment variables (and `.env`)."""

import warnings
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AnyUrl,
    BeforeValidator,
    EmailStr,
    PostgresDsn,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "ci", "staging", "production"]

# Placeholder secrets that must never be used outside local/CI environments.
INSECURE_DEFAULTS = {"changethis", "secret", "password", "admin", ""}


def parse_list(v: Any) -> list[str] | str:
    """Accept a comma-separated string or a JSON-style list."""
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    if isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # --- Project -------------------------------------------------------------
    PROJECT_NAME: str
    STACK_NAME: str
    ENVIRONMENT: Environment = "local"
    VERSION: str = "0.3.0"
    FRONTEND_HOST: str
    API_V1_STR: str = "/api/v1"

    # --- HTTP ----------------------------------------------------------------
    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_list)
    ] = []
    # Host headers accepted by TrustedHostMiddleware. "*" disables the check.
    ALLOWED_HOSTS: Annotated[list[str] | str, BeforeValidator(parse_list)] = ["*"]
    # Serverless (AWS Lambda): hold the end of each response until post-response
    # work (audit row, background tasks) has finished, because the runtime
    # freezes as soon as the response is complete.
    DEFER_RESPONSE_UNTIL_COMPLETE: bool = False
    # Behind CloudFront: reject requests without this X-Origin-Verify header and
    # take the client IP from CloudFront-Viewer-Address. Unset = disabled.
    ORIGIN_VERIFY_SECRET: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [
            self.FRONTEND_HOST
        ]

    # --- Auth ----------------------------------------------------------------
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48
    JWT_ISSUER: str | None = None
    JWT_AUDIENCE: str | None = None
    # Account lockout after repeated failed logins
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 15
    # Number of previous passwords a user may not reuse
    PASSWORD_HISTORY_DEPTH: int = 5

    @computed_field  # type: ignore[prop-decorator]
    @property
    def jwt_issuer(self) -> str:
        return self.JWT_ISSUER or self.STACK_NAME

    @computed_field  # type: ignore[prop-decorator]
    @property
    def jwt_audience(self) -> str:
        return self.JWT_AUDIENCE or f"{self.STACK_NAME}-api"

    # --- Rate limiting -------------------------------------------------------
    RATE_LIMIT_ENABLED: bool = True
    # memory:// (single process) or redis://host:6379 (shared across workers)
    RATE_LIMIT_STORAGE_URI: str = "memory://"

    # --- Initial super user --------------------------------------------------
    SUPER_USER_NAME: str
    SUPER_USER_EMAIL: EmailStr
    SUPER_USER_PASSWORD: str

    # --- Database ------------------------------------------------------------
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_SSLMODE: str = "prefer"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE_SECONDS: int = 1800
    DB_STATEMENT_TIMEOUT_MS: int = 30000

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=f"{self.POSTGRES_DB}?sslmode={self.POSTGRES_SSLMODE}",
        )

    # --- Email ---------------------------------------------------------------
    SMTP_TLS: bool = False
    SMTP_SSL: bool = False
    SMTP_PORT: int = 1025
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None
    # SQS queue URL. When set, emails are queued for the worker instead of being
    # sent from the request's BackgroundTasks.
    EMAIL_QUEUE_URL: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    # --- Observability -------------------------------------------------------
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    # OpenTelemetry tracing is enabled when an OTLP endpoint is configured.
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None
    OTEL_SERVICE_NAME: str | None = None
    METRICS_ENABLED: bool = True
    # Days to keep rows in user_activity / system_log (see app.db.maintenance)
    AUDIT_RETENTION_DAYS: int = 90

    # --- Validators ----------------------------------------------------------
    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    def _check_secret(self, name: str, value: str | None) -> None:
        if value is None or value.lower() in INSECURE_DEFAULTS:
            message = (
                f'The value of {name} is "{value}". For security, change it, '
                "at least for staging and production deployments."
            )
            if self.ENVIRONMENT in ("local", "ci"):
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_secure_secrets(self) -> Self:
        self._check_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)
        self._check_secret("SUPER_USER_PASSWORD", self.SUPER_USER_PASSWORD)
        if self.ENVIRONMENT not in ("local", "ci") and len(self.SECRET_KEY) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long.")
        return self


settings = Settings()
