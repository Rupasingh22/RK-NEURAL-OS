"""Analytics aggregation repository."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.document import Document
from app.models.execution import TaskExecution
from app.models.memory import MemoryEntry
from app.models.task import Task


class AnalyticsRepository:
    """Read-only aggregation queries scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_overview_counts(self, user_id: UUID) -> dict[str, int]:
        agent_row = (
            await self.session.execute(
                select(
                    func.count(Agent.id),
                    func.count(Agent.id).filter(Agent.enabled.is_(True)),
                ).where(Agent.user_id == user_id)
            )
        ).one()

        task_row = (
            await self.session.execute(
                select(
                    func.count(Task.id),
                    func.count(Task.id).filter(
                        Task.status.in_(["queued", "running", "draft"])
                    ),
                    func.count(Task.id).filter(Task.status == "completed"),
                    func.count(Task.id).filter(Task.status == "failed"),
                ).where(Task.user_id == user_id)
            )
        ).one()

        total_documents = int(
            (
                await self.session.execute(
                    select(func.count(Document.id)).where(Document.user_id == user_id)
                )
            ).scalar_one()
        )
        total_memories = int(
            (
                await self.session.execute(
                    select(func.count(MemoryEntry.id)).where(
                        MemoryEntry.user_id == user_id
                    )
                )
            ).scalar_one()
        )
        total_executions = int(
            (
                await self.session.execute(
                    select(func.count(TaskExecution.id)).where(
                        TaskExecution.user_id == user_id
                    )
                )
            ).scalar_one()
        )

        return {
            "total_agents": int(agent_row[0]),
            "enabled_agents": int(agent_row[1]),
            "total_tasks": int(task_row[0]),
            "active_tasks": int(task_row[1]),
            "completed_tasks": int(task_row[2]),
            "failed_tasks": int(task_row[3]),
            "total_documents": total_documents,
            "total_memories": total_memories,
            "total_executions": total_executions,
        }

    async def get_task_breakdowns(
        self, user_id: UUID
    ) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
        status_rows = (
            await self.session.execute(
                select(Task.status, func.count(Task.id))
                .where(Task.user_id == user_id)
                .group_by(Task.status)
            )
        ).all()
        priority_rows = (
            await self.session.execute(
                select(Task.priority, func.count(Task.id))
                .where(Task.user_id == user_id)
                .group_by(Task.priority)
            )
        ).all()
        return (
            [(str(row[0]), int(row[1])) for row in status_rows],
            [(str(row[0]), int(row[1])) for row in priority_rows],
        )

    async def get_agent_workloads(
        self, user_id: UUID
    ) -> list[tuple[Agent, int, int]]:
        agents = list(
            (
                await self.session.execute(
                    select(Agent)
                    .where(Agent.user_id == user_id)
                    .order_by(Agent.codename.asc())
                )
            )
            .scalars()
            .all()
        )
        task_counts = dict(
            (
                await self.session.execute(
                    select(Task.assigned_agent_id, func.count(Task.id))
                    .where(
                        Task.user_id == user_id,
                        Task.assigned_agent_id.is_not(None),
                    )
                    .group_by(Task.assigned_agent_id)
                )
            ).all()
        )
        exec_counts = dict(
            (
                await self.session.execute(
                    select(TaskExecution.agent_id, func.count(TaskExecution.id))
                    .where(
                        TaskExecution.user_id == user_id,
                        TaskExecution.agent_id.is_not(None),
                    )
                    .group_by(TaskExecution.agent_id)
                )
            ).all()
        )
        return [
            (
                agent,
                int(task_counts.get(agent.id, 0)),
                int(exec_counts.get(agent.id, 0)),
            )
            for agent in agents
        ]
