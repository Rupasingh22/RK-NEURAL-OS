"""Phase 8 schema: RAG document chunks, versioning, and AI evaluation tables.

Revision ID: 0006_phase8_rag_eval
Revises: 0005_phase7_tool_execution
Create Date: 2026-12-25 00:36:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase8_rag_eval"
down_revision: Union[str, None] = "0005_phase7_tool_execution"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Additive columns on existing documents table (preserves all Phase 1-7 data)
    op.add_column(
        "documents",
        sa.Column(
            "collection_name",
            sa.String(length=100),
            server_default="General",
            nullable=False,
        ),
    )
    op.add_column(
        "documents",
        sa.Column("content_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column(
            "indexing_status",
            sa.String(length=24),
            server_default="metadata_only",
            nullable=False,
        ),
    )
    op.add_column(
        "documents",
        sa.Column("indexing_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "documents",
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("extracted_text", sa.Text(), nullable=True),
    )
    op.create_index(
        op.f("ix_documents_collection_name"),
        "documents",
        ["collection_name"],
        unique=False,
    )
    op.create_index(
        op.f("ix_documents_content_hash"),
        "documents",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_documents_indexing_status"),
        "documents",
        ["indexing_status"],
        unique=False,
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("char_start", sa.Integer(), server_default="0", nullable=False),
        sa.Column("char_end", sa.Integer(), server_default="0", nullable=False),
        sa.Column("section_title", sa.String(length=200), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "embedding", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
        sa.Column("embedding_dim", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_document_chunks_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunks")),
    )
    op.create_index(
        op.f("ix_document_chunks_document_id"),
        "document_chunks",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_chunks_user_id"),
        "document_chunks",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "eval_datasets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_eval_datasets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_datasets")),
    )
    op.create_index(
        op.f("ix_eval_datasets_user_id"),
        "eval_datasets",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "eval_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "expected_keywords",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "expected_doc_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "ground_truth_answer", sa.Text(), server_default="", nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["eval_datasets.id"],
            name=op.f("fk_eval_cases_dataset_id_eval_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_eval_cases_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_cases")),
    )
    op.create_index(
        op.f("ix_eval_cases_dataset_id"),
        "eval_cases",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_eval_cases_user_id"),
        "eval_cases",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "eval_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "mode", sa.String(length=40), server_default="hybrid", nullable=False
        ),
        sa.Column("top_k", sa.Integer(), server_default="5", nullable=False),
        sa.Column("total_cases", sa.Integer(), server_default="0", nullable=False),
        sa.Column("avg_precision", sa.Float(), server_default="0", nullable=False),
        sa.Column("avg_recall", sa.Float(), server_default="0", nullable=False),
        sa.Column("avg_relevance", sa.Float(), server_default="0", nullable=False),
        sa.Column(
            "avg_faithfulness", sa.Float(), server_default="0", nullable=False
        ),
        sa.Column(
            "avg_citation_accuracy", sa.Float(), server_default="0", nullable=False
        ),
        sa.Column("avg_latency_ms", sa.Float(), server_default="0", nullable=False),
        sa.Column(
            "vector_backend",
            sa.String(length=64),
            server_default="postgresql_jsonb_cosine_fallback",
            nullable=False,
        ),
        sa.Column(
            "results_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["eval_datasets.id"],
            name=op.f("fk_eval_runs_dataset_id_eval_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_eval_runs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_runs")),
    )
    op.create_index(
        op.f("ix_eval_runs_dataset_id"),
        "eval_runs",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_eval_runs_user_id"),
        "eval_runs",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_eval_runs_created_at"),
        "eval_runs",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_eval_runs_created_at"), table_name="eval_runs")
    op.drop_index(op.f("ix_eval_runs_user_id"), table_name="eval_runs")
    op.drop_index(op.f("ix_eval_runs_dataset_id"), table_name="eval_runs")
    op.drop_table("eval_runs")
    op.drop_index(op.f("ix_eval_cases_user_id"), table_name="eval_cases")
    op.drop_index(op.f("ix_eval_cases_dataset_id"), table_name="eval_cases")
    op.drop_table("eval_cases")
    op.drop_index(op.f("ix_eval_datasets_user_id"), table_name="eval_datasets")
    op.drop_table("eval_datasets")
    op.drop_index(op.f("ix_document_chunks_user_id"), table_name="document_chunks")
    op.drop_index(
        op.f("ix_document_chunks_document_id"), table_name="document_chunks"
    )
    op.drop_table("document_chunks")
    op.drop_index(op.f("ix_documents_indexing_status"), table_name="documents")
    op.drop_index(op.f("ix_documents_content_hash"), table_name="documents")
    op.drop_index(op.f("ix_documents_collection_name"), table_name="documents")
    op.drop_column("documents", "extracted_text")
    op.drop_column("documents", "embedding_model")
    op.drop_column("documents", "version")
    op.drop_column("documents", "indexing_error")
    op.drop_column("documents", "indexing_status")
    op.drop_column("documents", "content_hash")
    op.drop_column("documents", "collection_name")
