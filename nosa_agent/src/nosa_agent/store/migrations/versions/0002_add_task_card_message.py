"""Add tasks.card_message_id

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("card_message_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint(op.f("uq_tasks_card_message_id"), "tasks", ["card_message_id"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_tasks_card_message_id"), "tasks", type_="unique")
    op.drop_column("tasks", "card_message_id")
