"""Phase 6 indexes: a person's open and done tasks, and their unread alerts.

Chosen by measuring (docs/phase-6-hardening.md, section 2). Plain CREATE INDEX, not
CONCURRENTLY: the live tables are small (the demo is rebuilt every 6 hours), so the short write
lock is harmless and the migration stays inside Alembic's transaction.

Revision ID: 543465763527
Revises: 0ab688d65c14
Create Date: 2026-12-19 17:38:16.307500

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "543465763527"
down_revision: str | Sequence[str] | None = "0ab688d65c14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_notifications_unread_user",
        "notifications",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("read_at IS NULL"),
    )
    op.create_index(
        "ix_tasks_done_assignee",
        "tasks",
        ["assignee_id", sa.literal_column("completed_at DESC"), sa.literal_column("id DESC")],
        unique=False,
        postgresql_where=sa.text("status = 'done'"),
    )
    op.create_index(
        "ix_tasks_open_assignee",
        "tasks",
        ["assignee_id", "due_at"],
        unique=False,
        postgresql_where=sa.text("status <> 'done'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_tasks_open_assignee", table_name="tasks", postgresql_where=sa.text("status <> 'done'")
    )
    op.drop_index(
        "ix_tasks_done_assignee", table_name="tasks", postgresql_where=sa.text("status = 'done'")
    )
    op.drop_index(
        "ix_notifications_unread_user",
        table_name="notifications",
        postgresql_where=sa.text("read_at IS NULL"),
    )
