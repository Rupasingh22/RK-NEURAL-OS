"""Phase 4 AI integration endpoints: presets, persisted conversations, and streaming."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.engine.prompts import list_presets
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.conversation import (
    AIConversationCreate,
    AIConversationDetailResponse,
    AIConversationResponse,
    AIConversationUpdate,
    SendMessageRequest,
    SendMessageResponse,
    SystemPromptPreset,
)
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/ai", tags=["AI Integration"])


@router.get(
    "/presets",
    response_model=list[SystemPromptPreset],
    summary="List built-in structured system prompt presets",
)
async def get_prompt_presets(
    _current_user: User = Depends(get_current_user),
) -> list[SystemPromptPreset]:
    return list_presets()


@router.post(
    "/conversations",
    response_model=AIConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a persisted AI conversation thread",
)
async def create_conversation(
    payload: AIConversationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationResponse:
    return await ConversationService(db).create_conversation(current_user, payload)


@router.get(
    "/conversations",
    response_model=PaginatedResponse[AIConversationResponse],
    summary="List authenticated user's persisted AI conversations",
)
async def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AIConversationResponse]:
    return await ConversationService(db).list_conversations(
        user=current_user, limit=limit, offset=offset
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=AIConversationDetailResponse,
    summary="Get an AI conversation and its full message history",
)
async def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationDetailResponse:
    return await ConversationService(db).get_conversation(current_user, conversation_id)


@router.patch(
    "/conversations/{conversation_id}",
    response_model=AIConversationResponse,
    summary="Update conversation title, model, system prompt, or parameters",
)
async def update_conversation(
    conversation_id: UUID,
    payload: AIConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationResponse:
    return await ConversationService(db).update_conversation(
        current_user, conversation_id, payload
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation and cascade all its messages",
)
async def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await ConversationService(db).delete_conversation(current_user, conversation_id)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=SendMessageResponse,
    summary="Send a prompt and receive a persisted non-streaming AI response",
)
async def send_conversation_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SendMessageResponse:
    return await ConversationService(db).send_message(
        current_user, conversation_id, payload
    )


@router.post(
    "/conversations/{conversation_id}/stream",
    summary="Send a prompt and stream the AI response token-by-token via SSE",
)
async def stream_conversation_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    service = ConversationService(db)
    generator = await service._get_owned_conversation(current_user, conversation_id)
    # Fail closed before opening SSE response headers when unconfigured
    service._resolve_request_params(generator, payload)
    return StreamingResponse(
        service.stream_message(current_user, conversation_id, payload),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
