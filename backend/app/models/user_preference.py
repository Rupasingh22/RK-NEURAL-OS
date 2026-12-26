"""User preferences ORM model."""

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class UserPreference(TimestampMixin, Base):
    """Per-user UI, AI staging, and system preferences."""

    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("max_agent_hops >= 1 AND max_agent_hops <= 50", name="max_hops_range"),
        CheckConstraint("health_poll_seconds >= 10 AND health_poll_seconds <= 300", name="poll_range"),
        CheckConstraint("log_retention_days >= 1 AND log_retention_days <= 365", name="retention_range"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    workspace_name: Mapped[str] = mapped_column(
        String(80), default="RK-NEURAL OS", nullable=False
    )
    default_priority: Mapped[str] = mapped_column(
        String(20), default="normal", nullable=False
    )
    telemetry_mode: Mapped[str] = mapped_column(
        String(30), default="strict-local", nullable=False
    )
    accent_theme: Mapped[str] = mapped_column(
        String(20), default="blue", nullable=False
    )
    compact_density: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    glass_effects: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    reduced_motion: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    default_provider_slot: Mapped[str] = mapped_column(
        String(120), default="Unconfigured (Staged for Phase 4)", nullable=False
    )
    default_model_slot: Mapped[str] = mapped_column(
        String(120), default="LangGraph Orchestrator Pending", nullable=False
    )
    max_agent_hops: Mapped[int] = mapped_column(
        Integer, default=8, nullable=False
    )
    require_verification_gate: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    strict_schema_validation: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    health_poll_seconds: Mapped[int] = mapped_column(
        Integer, default=30, nullable=False
    )
    log_retention_days: Mapped[int] = mapped_column(
        Integer, default=30, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="preferences")
