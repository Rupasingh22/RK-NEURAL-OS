"""Phase 4 orchestration schema: agent messages, approval checkpoints, execution outputs.

Revision ID: 0002_phase4_orchestration
Revises: 0001_initial_schema
Create Date: 2026-12-19 00:15:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase4_orchestration"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Extend tasks with autonomous execution output columns
    op.add_column("tasks", sa.Column("result_summary", sa.Text(), nullable=True))
    op.add_column(
        "tasks",
        sa.Column("final_output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    # Extend task_executions with Phase 4 runtime telemetry & checkpoint state
    op.add_column(
        "task_executions",
        sa.Column("provider", sa.String(length=60), nullable=True),
    )
    op.add_column(
        "task_executions",
        sa.Column("model", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "task_executions",
        sa.Column("hop_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "task_executions",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "task_executions",
        sa.Column("total_tokens", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "task_executions",
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "task_executions",
        sa.Column("current_node", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "task_executions",
        sa.Column(
            "output_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )

    # Create agent_messages table
    op.create_table(
        "agent_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("to_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("from_codename", sa.String(length=32), nullable=False),
        sa.Column("to_codename", sa.String(length=32), nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("stage_name", sa.String(length=80), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["task_executions.id"],
            name=op.f("fk_agent_messages_execution_id_task_executions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_agent_messages_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_agent_messages_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["from_agent_id"],
            ["agents.id"],
            name=op.f("fk_agent_messages_from_agent_id_agents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_agent_id"],
            ["agents.id"],
            name=op.f("fk_agent_messages_to_agent_id_agents"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_messages")),
    )
    op.create_index(
        op.f("ix_agent_messages_execution_id"),
        "agent_messages",
        ["execution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_messages_task_id"), "agent_messages", ["task_id"], unique=False
    )
    op.create_index(
        op.f("ix_agent_messages_user_id"), "agent_messages", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_agent_messages_message_type"),
        "agent_messages",
        ["message_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_messages_created_at"),
        "agent_messages",
        ["created_at"],
        unique=False,
    )

    # Create approval_checkpoints table
    op.create_table(
        "approval_checkpoints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("checkpoint_key", sa.String(length=80), nullable=False),
        sa.Column("stage_name", sa.String(length=80), nullable=False),
        sa.Column("action_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "proposed_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["task_executions.id"],
            name=op.f("fk_approval_checkpoints_execution_id_task_executions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_approval_checkpoints_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_approval_checkpoints_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_checkpoints")),
    )
    op.create_index(
        op.f("ix_approval_checkpoints_execution_id"),
        "approval_checkpoints",
        ["execution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_approval_checkpoints_task_id"),
        "approval_checkpoints",
        ["task_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_approval_checkpoints_user_id"),
        "approval_checkpoints",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_approval_checkpoints_status"),
        "approval_checkpoints",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_approval_checkpoints_status"), table_name="approval_checkpoints")
    op.drop_index(op.f("ix_approval_checkpoints_user_id"), table_name="approval_checkpoints")
    op.drop_index(op.f("ix_approval_checkpoints_task_id"), table_name="approval_checkpoints")
    op.drop_index(op.f("ix_approval_checkpoints_execution_id"), table_name="approval_checkpoints")
    op.drop_table("approval_checkpoints")

    op.drop_index(op.f("ix_agent_messages_created_at"), table_name="agent_messages")
    op.drop_index(op.f("ix_agent_messages_message_type"), table_name="agent_messages")
    op.drop_index(op.f("ix_agent_messages_user_id"), table_name="agent_messages")
    op.drop_index(op.f("ix_agent_messages_task_id"), table_name="agent_messages")
    op.drop_index(op.f("ix_agent_messages_execution_id"), table_name="agent_messages")
    op.drop_table("agent_messages")

    op.drop_column("task_executions", "output_payload")
    op.drop_column("task_executions", "current_node")
    op.drop_column("task_executions", "cancel_requested")
    op.drop_column("task_executions", "total_tokens")
    op.drop_column("task_executions", "retry_count")
    op.drop_column("task_executions", "hop_count")
    op.drop_column("task_executions", "model")
    op.drop_column("task_executions", "provider")

    op.drop_column("tasks", "final_output")
    op.drop_column("tasks", "result_summary")
