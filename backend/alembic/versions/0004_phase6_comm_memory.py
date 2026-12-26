"""Phase 6 schema: advanced agent communication tracing and versioned scoped memory.

Revision ID: 0004_phase6_comm_memory
Revises: 0003_phase4_ai_conversations
Create Date: 2026-12-24 21:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase6_comm_memory"
down_revision: Union[str, None] = "0003_phase4_ai_conversations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Advanced agent communication metadata & idempotency
    op.add_column(
        "agent_messages",
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "agent_messages",
        sa.Column("correlation_id", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "agent_messages",
        sa.Column(
            "delivery_status",
            sa.String(length=24),
            nullable=False,
            server_default="delivered",
        ),
    )
    op.create_index(
        op.f("ix_agent_messages_correlation_id"),
        "agent_messages",
        ["correlation_id"],
        unique=False,
    )
    op.create_index(
        "uq_agent_messages_exec_idempotency",
        "agent_messages",
        ["execution_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    # Advanced scoped & versioned memory metadata
    op.add_column(
        "memory_entries",
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "memory_entries",
        sa.Column(
            "scope",
            sa.String(length=24),
            nullable=False,
            server_default="global",
        ),
    )
    op.add_column(
        "memory_entries",
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.add_column(
        "memory_entries",
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.create_foreign_key(
        op.f("fk_memory_entries_task_id_tasks"),
        "memory_entries",
        "tasks",
        ["task_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_memory_entries_task_id"),
        "memory_entries",
        ["task_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_memory_entries_scope"),
        "memory_entries",
        ["scope"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_memory_entries_scope"), table_name="memory_entries")
    op.drop_index(op.f("ix_memory_entries_task_id"), table_name="memory_entries")
    op.drop_constraint(
        op.f("fk_memory_entries_task_id_tasks"),
        "memory_entries",
        type_="foreignkey",
    )
    op.drop_column("memory_entries", "metadata_json")
    op.drop_column("memory_entries", "version")
    op.drop_column("memory_entries", "scope")
    op.drop_column("memory_entries", "task_id")

    op.drop_index("uq_agent_messages_exec_idempotency", table_name="agent_messages")
    op.drop_index(op.f("ix_agent_messages_correlation_id"), table_name="agent_messages")
    op.drop_column("agent_messages", "delivery_status")
    op.drop_column("agent_messages", "correlation_id")
    op.drop_column("agent_messages", "idempotency_key")
