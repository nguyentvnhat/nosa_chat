"""Create task tables

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_agent_settings")),
    )
    op.create_table(
        "boards",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("project_id", sa.BigInteger(), nullable=True),
        sa.Column("stream_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(project_id IS NULL) <> (stream_id IS NULL)", name=op.f("ck_boards_exactly_one_owner")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_boards")),
        sa.UniqueConstraint("project_id", name=op.f("uq_boards_project_id")),
        sa.UniqueConstraint("stream_id", name=op.f("uq_boards_stream_id")),
    )
    op.create_table(
        "board_columns",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("board_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_done_column", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("wip_limit", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "wip_limit IS NULL OR wip_limit > 0", name=op.f("ck_board_columns_wip_limit_positive")
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_board_columns_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_board_columns")),
    )
    op.create_index(
        "uq_board_columns_board_id_position", "board_columns", ["board_id", "position"], unique=True
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("board_id", sa.BigInteger(), nullable=False),
        sa.Column("column_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("number", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("assignee_zulip_id", sa.BigInteger(), nullable=True),
        sa.Column("creator_zulip_id", sa.BigInteger(), nullable=False),
        sa.Column("priority", sa.Text(), server_default="medium", nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("home_stream_id", sa.BigInteger(), nullable=False),
        sa.Column("topic_name", sa.Text(), nullable=False),
        sa.Column("source_message_id", sa.BigInteger(), nullable=True),
        sa.Column("parent_task_id", sa.BigInteger(), nullable=True),
        sa.Column("recurrence_rule", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "priority IN ('urgent', 'high', 'medium', 'low')", name=op.f("ck_tasks_priority_valid")
        ),
        sa.CheckConstraint(
            "status IN ('pending_confirm', 'active', 'done', 'cancelled')",
            name=op.f("ck_tasks_status_valid"),
        ),
        sa.CheckConstraint(
            "start_at IS NULL OR due_at IS NULL OR start_at <= due_at",
            name=op.f("ck_tasks_start_before_due"),
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_tasks_version_positive")),
        sa.ForeignKeyConstraint(["board_id"], ["boards.id"], name=op.f("fk_tasks_board_id_boards")),
        sa.ForeignKeyConstraint(
            ["column_id"], ["board_columns.id"], name=op.f("fk_tasks_column_id_board_columns")
        ),
        sa.ForeignKeyConstraint(
            ["parent_task_id"], ["tasks.id"], name=op.f("fk_tasks_parent_task_id_tasks")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
        sa.UniqueConstraint("number", name=op.f("uq_tasks_number")),
        sa.UniqueConstraint("source_message_id", name=op.f("uq_tasks_source_message_id")),
    )
    op.create_index(
        "ix_tasks_assignee_zulip_id_status", "tasks", ["assignee_zulip_id", "status"], unique=False
    )
    op.create_index(
        "ix_tasks_board_id_column_id_position",
        "tasks",
        ["board_id", "column_id", "position"],
        unique=False,
    )
    op.create_table(
        "task_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("actor_zulip_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("field", sa.Text(), nullable=True),
        sa.Column("old_value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("new_value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name=op.f("fk_task_events_task_id_tasks")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_events")),
    )
    op.create_index(
        "ix_task_events_task_id_created_at", "task_events", ["task_id", "created_at"], unique=False
    )
    # Task history is append-only.
    op.execute(
        """
        CREATE FUNCTION task_events_forbid_change() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'task_events rows cannot be updated or deleted';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER task_events_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON task_events
        FOR EACH STATEMENT EXECUTE FUNCTION task_events_forbid_change()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER task_events_append_only ON task_events")
    op.execute("DROP FUNCTION task_events_forbid_change()")
    op.drop_index("ix_task_events_task_id_created_at", table_name="task_events")
    op.drop_table("task_events")
    op.drop_index("ix_tasks_board_id_column_id_position", table_name="tasks")
    op.drop_index("ix_tasks_assignee_zulip_id_status", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index("uq_board_columns_board_id_position", table_name="board_columns")
    op.drop_table("board_columns")
    op.drop_table("boards")
    op.drop_table("agent_settings")
