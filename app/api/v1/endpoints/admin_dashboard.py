from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, status
from fastapi_pagination.ext.sqlmodel import apaginate
from pydantic import AfterValidator, EmailStr

from app.api.deps import AllowSuper, AllowSuperOrAdmin
from app.core import email as email_utils
from app.crud import system_log as system_log_crud
from app.db.database import SessionDependency
from app.models.admin_dashboard import AdminDashboardReport
from app.models.generic import Message
from app.models.pagination import Page
from app.models.system_log import SystemLogPublic
from app.models.validators import reject_unsupported_text
from app.services import admin_dashboard as admin_dashboard_service

router = APIRouter()


@router.get("/stats", response_model=AdminDashboardReport)
async def read_admin_dashboard_stats(
    session: SessionDependency,
    _current_user: AllowSuperOrAdmin,
) -> AdminDashboardReport:
    """Regular-user activity metrics and trends (SUPER and ADMIN)."""
    return await admin_dashboard_service.get_admin_dashboard_stats(session)


@router.get("/logs", response_model=Page[SystemLogPublic])
async def read_system_logs(
    session: SessionDependency,
    _current_user: AllowSuper,
    level: Annotated[str | None, AfterValidator(reject_unsupported_text)] = None,
    q: Annotated[
        str | None,
        Query(
            max_length=200,
            description="Case-insensitive search in message, path and user ID",
        ),
        AfterValidator(reject_unsupported_text),
    ] = None,
) -> Page[SystemLogPublic]:
    """System error logs, newest first (SUPER only)."""
    statement = system_log_crud.system_logs_query(level=level, search=q)
    return await apaginate(session, statement)  # type: ignore[no-any-return]


@router.get("/error-test")
async def trigger_error(_current_user: AllowSuper) -> None:
    """Raise an unhandled error to verify error logging and alerting (SUPER only)."""
    raise RuntimeError("This is a deliberate test error.")


@router.post(
    "/test-email", response_model=Message, status_code=status.HTTP_202_ACCEPTED
)
async def send_test_email(
    email_to: EmailStr,
    _current_user: AllowSuper,
    background_tasks: BackgroundTasks,
) -> Message:
    """Send a test email to verify SMTP settings (SUPER only)."""
    email_data = email_utils.generate_test_email(email_to=email_to)
    background_tasks.add_task(
        email_utils.send_email,
        email_to=email_to,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )
    return Message(message="Test email queued")
