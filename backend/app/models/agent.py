"""Agent and AgentConfiguration ORM models."""

from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.execution import TaskExecution
    from app.models.task import Task
    from app.models.user import User


class Agent(TimestampMixin, Base):
    """Autonomous agent profile isolated per user."""

    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("user_id", "role_key", name="uq_agents_user_role_key"),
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
    role_key: Mapped[str] = mapped_column(String(40), nullable=False)
    codename: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    role_title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="standby", nullable=False
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    capabilities: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="agents")
    configuration: Mapped["AgentConfiguration | None"] = relationship(
        back_populates="agent",
        cascade="all, delete-orphan",
        uselist=False,
    )
    tasks: Mapped[list["Task"]] = relationship(back_populates="assigned_agent")
    executions: Mapped[list["TaskExecution"]] = relationship(back_populates="agent")


class AgentConfiguration(TimestampMixin, Base):
    """Runtime configuration parameters for a specific agent."""

    __tablename__ = "agent_configurations"
    __table_args__ = (
        CheckConstraint(
            "temperature >= 0.0 AND temperature <= 2.0",
            name="temperature_range",
        ),
        CheckConstraint("max_tokens >= 256", name="max_tokens_min"),
        CheckConstraint("concurrency_limit >= 1", name="concurrency_min"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    agent_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    model_slot: Mapped[str] = mapped_column(String(120), nullable=False)
    temperature: Mapped[float] = mapped_column(
        Float, default=0.2, nullable=False
    )
    max_tokens: Mapped[int] = mapped_column(
        Integer, default=4096, nullable=False
    )
    concurrency_limit: Mapped[int] = mapped_column(
        Integer, default=3, nullable=False
    )
    tool_access: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    agent: Mapped["Agent"] = relationship(back_populates="configuration")
