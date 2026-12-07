"""Create task_watchers

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "task_watchers",
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("user_zulip_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_watchers_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "user_zulip_id", name=op.f("pk_task_watchers")),
    )
    # The creator follows the tasks they assign to someone else.
    op.execute(
        """
        INSERT INTO task_watchers (task_id, user_zulip_id)
        SELECT id, creator_zulip_id FROM tasks
        WHERE assignee_zulip_id IS DISTINCT FROM creator_zulip_id
        """
    )


def downgrade() -> None:
    op.drop_table("task_watchers")
