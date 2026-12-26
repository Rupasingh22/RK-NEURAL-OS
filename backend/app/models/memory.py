"""MemoryEntry ORM model."""

from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class MemoryEntry(TimestampMixin, Base):
    """Persisted short-term or long-term memory entry."""

    __tablename__ = "memory_entries"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    tier: Mapped[str] = mapped_column(
        String(24), index=True, nullable=False
    )
    memory_key: Mapped[str] = mapped_column(
        String(160), index=True, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        String(120), default="Operator Console", nullable=False
    )
    importance: Mapped[str] = mapped_column(
        String(16), default="medium", nullable=False
    )
    pinned: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    ttl_label: Mapped[str] = mapped_column(
        String(60), default="Persistent", nullable=False
    )
    task_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    scope: Mapped[str] = mapped_column(
        String(24), default="global", index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="memories")
