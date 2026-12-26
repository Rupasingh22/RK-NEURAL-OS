"""Knowledge Hub Document metadata ORM model."""

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class Document(TimestampMixin, Base):
    """Persisted Knowledge Hub document metadata record."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        CheckConstraint("indexed_chunks >= 0", name="chunks_non_negative"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(
        String(50), index=True, nullable=False
    )
    mime_type: Mapped[str] = mapped_column(
        String(120), default="text/plain", nullable=False
    )
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    indexed_chunks: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    # Phase 8 RAG fields
    collection_name: Mapped[str] = mapped_column(
        String(100), default="General", index=True, nullable=False
    )
    content_hash: Mapped[str | None] = mapped_column(
        String(64), index=True, nullable=True
    )
    indexing_status: Mapped[str] = mapped_column(
        String(24), default="metadata_only", index=True, nullable=False
    )
    indexing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    embedding_model: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="documents")
