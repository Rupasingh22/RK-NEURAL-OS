"""Memory Center service with Phase 6 versioned upsert, semantic search, and lifecycle cleanup."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.engine.context import retrieve_relevant_context
from app.models.memory import MemoryEntry
from app.models.user import User
from app.repositories.memory_repository import MemoryRepository
from app.schemas.common import PaginatedResponse
from app.schemas.memory import (
    MemoryCreateRequest,
    MemoryPurgeRequest,
    MemoryPurgeResponse,
    MemoryResponse,
    MemorySearchItem,
    MemorySearchRequest,
    MemorySearchResponse,
    MemoryUpdateRequest,
    MemoryUpsertRequest,
)


class MemoryService:
    """Manages user-scoped short-term, long-term, task, and shared memory entries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.memories = MemoryRepository(session)

    async def create_memory(
        self, user: User, payload: MemoryCreateRequest
    ) -> MemoryResponse:
        entry = MemoryEntry(
            user_id=user.id,
            task_id=payload.task_id,
            tier=payload.tier,
            scope=payload.scope,
            version=1,
            memory_key=payload.memory_key.strip(),
            content=payload.content.strip(),
            source=payload.source.strip(),
            importance=payload.importance,
            pinned=payload.pinned,
            ttl_label=payload.ttl_label.strip(),
            metadata_json=dict(payload.metadata_json),
        )
        self.session.add(entry)
        await self.session.commit()
        await self.session.refresh(entry)
        return MemoryResponse.model_validate(entry)

    async def upsert_memory(
        self, user: User, payload: MemoryUpsertRequest
    ) -> MemoryResponse:
        """Conflict-safe versioned upsert by (user_id, tier, memory_key)."""
        key = payload.memory_key.strip()
        stmt = (
            select(MemoryEntry)
            .where(
                MemoryEntry.user_id == user.id,
                MemoryEntry.tier == payload.tier,
                MemoryEntry.memory_key == key,
            )
            .order_by(MemoryEntry.updated_at.desc())
        )
        existing = (await self.session.execute(stmt)).scalars().first()
        if existing is None:
            return await self.create_memory(user, payload)

        if (
            payload.expected_version is not None
            and existing.version != payload.expected_version
        ):
            raise ConflictError(
                f"Memory version conflict: expected v{payload.expected_version}, found v{existing.version}"
            )

        existing.content = payload.content.strip()
        existing.source = payload.source.strip()
        existing.importance = payload.importance
        existing.pinned = payload.pinned
        existing.ttl_label = payload.ttl_label.strip()
        existing.scope = payload.scope
        existing.task_id = payload.task_id
        existing.metadata_json = dict(payload.metadata_json)
        existing.version = int(existing.version or 1) + 1
        await self.session.commit()
        await self.session.refresh(existing)
        return MemoryResponse.model_validate(existing)

    async def search_memories(
        self, user: User, payload: MemorySearchRequest
    ) -> MemorySearchResponse:
        result = await retrieve_relevant_context(
            session=self.session,
            user_id=user.id,
            query_text=payload.query,
            include_memories=True,
            include_documents=False,
            max_memories=payload.limit,
            task_id=payload.task_id,
            scopes=list(payload.scopes) if payload.scopes else None,
            token_budget=payload.token_budget,
        )
        items = [MemorySearchItem(**m) for m in result.get("memories", [])]
        return MemorySearchResponse(
            query=payload.query,
            token_budget=payload.token_budget,
            used_tokens=int(result.get("used_tokens") or 0),
            items=items,
        )

    async def purge_memories(
        self, user: User, payload: MemoryPurgeRequest
    ) -> MemoryPurgeResponse:
        filters = [
            MemoryEntry.user_id == user.id,
            MemoryEntry.tier == payload.tier,
            MemoryEntry.pinned.is_(False),
        ]
        if payload.task_id is not None:
            filters.append(MemoryEntry.task_id == payload.task_id)
        res = await self.session.execute(delete(MemoryEntry).where(*filters))
        await self.session.commit()
        return MemoryPurgeResponse(deleted_count=int(res.rowcount or 0))

    async def list_memories(
        self,
        user: User,
        tier: str | None = None,
        search: str | None = None,
        pinned: bool | None = None,
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[MemoryResponse]:
        items, total = await self.memories.list_for_user(
            user_id=user.id,
            tier=tier,
            search=search,
            pinned=pinned,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[MemoryResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def update_memory(
        self, user: User, memory_id: UUID, payload: MemoryUpdateRequest
    ) -> MemoryResponse:
        entry = await self.memories.get_for_user(user.id, memory_id)
        if entry is None:
            raise NotFoundError("Memory entry not found")

        updates = payload.model_dump(exclude_unset=True)
        expected_version = updates.pop("expected_version", None)
        if expected_version is not None and entry.version != expected_version:
            raise ConflictError(
                f"Memory version conflict: expected v{expected_version}, found v{entry.version}"
            )

        for field, value in updates.items():
            if isinstance(value, str):
                value = value.strip()
            setattr(entry, field, value)
        entry.version = int(entry.version or 1) + 1

        await self.session.commit()
        await self.session.refresh(entry)
        return MemoryResponse.model_validate(entry)

    async def delete_memory(self, user: User, memory_id: UUID) -> None:
        entry = await self.memories.get_for_user(user.id, memory_id)
        if entry is None:
            raise NotFoundError("Memory entry not found")
        await self.memories.delete(entry)
        await self.session.commit()
