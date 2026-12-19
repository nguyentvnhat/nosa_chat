"""Add tasks.last_comment_at

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("last_comment_at", sa.DateTime(timezone=True), nullable=True))
    # Digests queued a "comment" notification for each message in a
    # task's topic that had someone to tell, the closest record there is.
    notifications = sa.table(
        "notifications", sa.column("task_id"), sa.column("field"), sa.column("created_at")
    )
    tasks = sa.table("tasks", sa.column("id"), sa.column("last_comment_at"))
    comments = (
        sa.select(notifications.c.task_id, sa.func.max(notifications.c.created_at).label("at"))
        .where(notifications.c.field == "comment")
        .group_by(notifications.c.task_id)
        .subquery()
    )
    op.execute(
        tasks.update().where(tasks.c.id == comments.c.task_id).values(last_comment_at=comments.c.at)
    )


def downgrade() -> None:
    op.drop_column("tasks", "last_comment_at")
