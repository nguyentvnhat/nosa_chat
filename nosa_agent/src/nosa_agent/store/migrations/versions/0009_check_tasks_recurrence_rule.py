"""Check tasks.recurrence_rule

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        op.f("ck_tasks_recurrence_rule_valid"),
        "tasks",
        "recurrence_rule IN ('daily', 'weekly', 'monthly')",
    )
    # Finds the next occurrence of a recurring task (E3-T05).
    op.create_index("ix_tasks_parent_task_id", "tasks", ["parent_task_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_parent_task_id", table_name="tasks")
    op.drop_constraint(op.f("ck_tasks_recurrence_rule_valid"), "tasks", type_="check")
