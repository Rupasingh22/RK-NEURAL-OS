"""MemoryEntry repository."""

from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import MemoryEntry


class MemoryRepository:
    """Data access methods for user-scoped MemoryEntry records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: UUID,
        tier: str,
        memory_key: str,
        content: str,
        source: str,
        importance: str,
        pinned: bool,
        ttl_label: str,
    ) -> MemoryEntry:
        entry = MemoryEntry(
            user_id=user_id,
            tier=tier,
            memory_key=memory_key,
            content=content,
            source=source,
            importance=importance,
            pinned=pinned,
            ttl_label=ttl_label,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_for_user(
        self,
        user_id: UUID,
        tier: str | None = None,
        search: str | None = None,
        pinned: bool | None = None,
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[MemoryEntry], int]:
        filters = [MemoryEntry.user_id == user_id]
        if tier:
            filters.append(MemoryEntry.tier == tier)
        if pinned is not None:
            filters.append(MemoryEntry.pinned == pinned)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                MemoryEntry.memory_key.ilike(pattern)
                | MemoryEntry.content.ilike(pattern)
                | MemoryEntry.source.ilike(pattern)
            )

        count_stmt = select(func.count(MemoryEntry.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        order_fn = asc if sort_order == "asc" else desc
        stmt = (
            select(MemoryEntry)
            .where(*filters)
            .order_by(desc(MemoryEntry.pinned), order_fn(MemoryEntry.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(
        self, user_id: UUID, memory_id: UUID
    ) -> MemoryEntry | None:
        stmt = select(MemoryEntry).where(
            MemoryEntry.id == memory_id, MemoryEntry.user_id == user_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def delete(self, entry: MemoryEntry) -> None:
        await self.session.delete(entry)
        await self.session.flush()
