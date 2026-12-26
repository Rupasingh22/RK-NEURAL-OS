"""Memory Center CRUD endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.memory import (
    MemoryCreateRequest,
    MemoryPurgeRequest,
    MemoryPurgeResponse,
    MemoryResponse,
    MemorySearchRequest,
    MemorySearchResponse,
    MemoryUpdateRequest,
    MemoryUpsertRequest,
)
from app.services.memory_service import MemoryService

router = APIRouter(prefix="/memory", tags=["Memory"])


@router.get(
    "",
    response_model=PaginatedResponse[MemoryResponse],
    summary="List memory entries with tier and search filters",
)
async def list_memories(
    tier: Literal["short_term", "long_term"] | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    pinned: bool | None = Query(default=None),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[MemoryResponse]:
    return await MemoryService(db).list_memories(
        user=current_user,
        tier=tier,
        search=search,
        pinned=pinned,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a memory entry",
)
async def create_memory(
    payload: MemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    return await MemoryService(db).create_memory(current_user, payload)


@router.post(
    "/upsert",
    response_model=MemoryResponse,
    summary="Conflict-safe versioned upsert by (tier, memory_key)",
)
async def upsert_memory(
    payload: MemoryUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    return await MemoryService(db).upsert_memory(current_user, payload)


@router.post(
    "/search",
    response_model=MemorySearchResponse,
    summary="Semantic/ranked memory retrieval with token budget",
)
async def search_memories(
    payload: MemorySearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemorySearchResponse:
    return await MemoryService(db).search_memories(current_user, payload)


@router.post(
    "/purge",
    response_model=MemoryPurgeResponse,
    summary="Purge unpinned temporary memory entries safely",
)
async def purge_memories(
    payload: MemoryPurgeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryPurgeResponse:
    return await MemoryService(db).purge_memories(current_user, payload)


@router.patch(
    "/{memory_id}",
    response_model=MemoryResponse,
    summary="Update a memory entry",
)
async def update_memory(
    memory_id: UUID,
    payload: MemoryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    return await MemoryService(db).update_memory(current_user, memory_id, payload)


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a memory entry",
)
async def delete_memory(
    memory_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await MemoryService(db).delete_memory(current_user, memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
