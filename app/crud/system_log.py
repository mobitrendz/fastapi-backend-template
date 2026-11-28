import uuid
from typing import Any

from sqlalchemy import String, cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, or_, select
from sqlmodel.sql.expression import SelectOfScalar

from app.models.system_log import SystemLog


async def create_system_log(
    *,
    session: AsyncSession,
    level: str,
    message: str,
    stack_trace: str | None = None,
    path: str | None = None,
    method: str | None = None,
    status_code: int | None = None,
    user_id: uuid.UUID | None = None,
    context: dict[str, Any] | None = None,
) -> SystemLog:
    db_log = SystemLog(
        level=level,
        message=message,
        stack_trace=stack_trace,
        path=path,
        method=method,
        status_code=status_code,
        user_id=user_id,
        context=context,
    )
    session.add(db_log)
    await session.commit()
    await session.refresh(db_log)
    return db_log


def system_logs_query(
    *, level: str | None = None, search: str | None = None
) -> SelectOfScalar[SystemLog]:
    """Newest first; ``id`` breaks ties so that pages never overlap."""
    statement = select(SystemLog).order_by(
        col(SystemLog.created_at).desc(), col(SystemLog.id).desc()
    )
    if level:
        statement = statement.where(SystemLog.level == level)
    if search:
        # autoescape: "%" and "_" in the search term are literal characters
        statement = statement.where(
            or_(
                col(SystemLog.message).icontains(search, autoescape=True),
                col(SystemLog.path).icontains(search, autoescape=True),
                cast(col(SystemLog.user_id), String).icontains(search, autoescape=True),
            )
        )
    return statement
