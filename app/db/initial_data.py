"""Seed the initial SUPER user. Idempotent; safe to run on every deploy.

Run with ``python -m app.db.initial_data`` (the Docker ``prestart`` job does this).
"""

import asyncio

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import setup_logging
from app.crud import user as user_crud
from app.db import database
from app.models.user import UserCreate, UserRole

logger = structlog.get_logger(__name__)


async def init_db(session: AsyncSession) -> None:
    # Tables are created by Alembic migrations, never with create_all().
    user = await user_crud.get_user_by_email(
        session=session, email=settings.SUPER_USER_EMAIL
    )
    if user:
        logger.info("Initial super user already present")
        return

    await user_crud.create_user(
        session=session,
        user_create=UserCreate(
            full_name=settings.SUPER_USER_NAME,
            email=settings.SUPER_USER_EMAIL,
            password=settings.SUPER_USER_PASSWORD,
            role=UserRole.SUPER,
        ),
    )
    logger.info("Initial super user created")


async def init() -> None:
    async with database.async_session_maker() as session:
        await init_db(session)


async def main() -> None:
    try:
        await init()
    finally:
        await database.engine.dispose()


if __name__ == "__main__":
    setup_logging()
    asyncio.run(main())
