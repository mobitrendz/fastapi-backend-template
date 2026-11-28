"""Importing this package registers every table on ``SQLModel.metadata``
(used by Alembic autogenerate and the test suite)."""

from app.models.activity import UserActivity
from app.models.system_log import SystemLog
from app.models.todo import ToDoList
from app.models.user import PasswordHistory, User

__all__ = ["PasswordHistory", "SystemLog", "ToDoList", "User", "UserActivity"]
