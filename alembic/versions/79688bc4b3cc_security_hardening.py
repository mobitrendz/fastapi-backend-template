"""Security hardening: token version, login lockout, updated_at, cascades,
case-insensitive unique email.

Revision ID: 79688bc4b3cc
Revises: fbe7be3bfe7a
Create Date: 2026-11-26 23:18:14.961718

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "79688bc4b3cc"
down_revision: str | Sequence[str] | None = "fbe7be3bfe7a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TODO_USER_FK = "todo_list_user_id_fkey"


def upgrade() -> None:
    # todo_list: updated_at + delete todos together with their owner
    op.add_column(
        "todo_list", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute("UPDATE todo_list SET updated_at = created_at")
    op.drop_constraint(TODO_USER_FK, "todo_list", type_="foreignkey")
    op.create_foreign_key(
        TODO_USER_FK, "todo_list", "user", ["user_id"], ["id"], ondelete="CASCADE"
    )

    # user: token revocation, lockout, updated_at
    op.add_column(
        "user",
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "user",
        sa.Column(
            "failed_login_attempts", sa.Integer(), server_default="0", nullable=False
        ),
    )
    op.add_column(
        "user", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "user", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute('UPDATE "user" SET updated_at = created_at')

    # Emails are stored lower-case from now on. This fails if two existing
    # accounts differ only by letter case; resolve those duplicates first.
    op.execute('UPDATE "user" SET email = lower(trim(email))')
    op.create_index(
        "ix_user_email_lower",
        "user",
        [sa.literal_column("lower(email)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_user_email_lower", table_name="user")
    op.drop_column("user", "updated_at")
    op.drop_column("user", "locked_until")
    op.drop_column("user", "failed_login_attempts")
    op.drop_column("user", "token_version")
    op.drop_constraint(TODO_USER_FK, "todo_list", type_="foreignkey")
    op.create_foreign_key(TODO_USER_FK, "todo_list", "user", ["user_id"], ["id"])
    op.drop_column("todo_list", "updated_at")
