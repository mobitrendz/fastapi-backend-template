"""Domain exceptions and RFC 9457 (Problem Details) error responses.

Services and CRUD code raise `AppError` subclasses and never import FastAPI's
`HTTPException`. The handlers below translate both kinds of exception into a
single `application/problem+json` shape:

    {"type": "...", "title": "...", "status": 404, "detail": "...", "instance": "/path"}

`detail` stays a human-readable string for application errors. For request
validation errors (422) it remains FastAPI's list of field errors so existing
clients keep working.
"""

import re
import traceback
from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)

PROBLEM_JSON = "application/problem+json"
_SURROGATES = re.compile("[\ud800-\udfff]")


class AppError(Exception):
    """Base class for expected, client-facing errors."""

    status_code: int = 400
    title: str | None = None

    def __init__(self, detail: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.headers = headers


class BadRequestError(AppError):
    status_code = 400


class AuthenticationError(AppError):
    status_code = 401

    def __init__(self, detail: str = "Could not validate credentials") -> None:
        super().__init__(detail, headers={"WWW-Authenticate": "Bearer"})


class PermissionDeniedError(AppError):
    status_code = 403


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class LockedError(AppError):
    status_code = 423


def problem(
    *,
    status: int,
    detail: Any,
    instance: str,
    title: str | None = None,
    headers: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    phrase = (
        HTTPStatus(status).phrase if status in HTTPStatus._value2member_map_ else ""
    )
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": title or phrase,
        "status": status,
        "detail": detail,
        "instance": instance,
    }
    if extra:
        body.update(extra)
    return JSONResponse(
        status_code=status,
        content=jsonable_encoder(body),
        headers=headers,
        media_type=PROBLEM_JSON,
    )


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AppError):  # pragma: no cover - registration guarantees type
        raise exc
    return problem(
        status=exc.status_code,
        title=exc.title,
        detail=exc.detail,
        instance=request.url.path,
        headers=exc.headers,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, StarletteHTTPException
    ):  # pragma: no cover - registration guarantees type
        raise exc
    return problem(
        status=exc.status_code,
        detail=exc.detail,
        instance=request.url.path,
        headers=getattr(exc, "headers", None),
    )


def _utf8_safe(value: Any) -> Any:
    """Replace unpaired surrogates, which cannot be encoded in a response.

    Validation errors echo the rejected input, including dictionary keys.
    """
    if isinstance(value, str):
        return _SURROGATES.sub("\ufffd", value)
    if isinstance(value, dict):
        return {_utf8_safe(k): _utf8_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_utf8_safe(item) for item in value]
    return value


async def validation_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    if not isinstance(
        exc, RequestValidationError
    ):  # pragma: no cover - registration guarantees type
        raise exc
    return problem(
        status=422,
        title="Validation Error",
        detail=_utf8_safe(exc.errors()),
        instance=request.url.path,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log unexpected errors (including to the system_log table) and hide internals."""
    from app.crud.system_log import create_system_log
    from app.db import database

    stack_trace = "".join(traceback.format_exception(exc))
    logger.error("Unhandled exception", error=str(exc), path=request.url.path)

    try:
        async with database.async_session_maker() as session:
            user = getattr(request.state, "user", None)
            await create_system_log(
                session=session,
                level="ERROR",
                message=str(exc),
                stack_trace=stack_trace,
                path=request.url.path,
                method=request.method,
                status_code=500,
                user_id=getattr(user, "id", None),
                context={
                    "query_params": str(request.query_params),
                    "client": request.client.host if request.client else "unknown",
                    "request_id": getattr(request.state, "request_id", None),
                },
            )
    except Exception as log_exc:
        logger.error("Failed to log exception to database", error=str(log_exc))

    return problem(
        status=500,
        detail="An internal server error occurred. The administrators have been notified.",
        instance=request.url.path,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
