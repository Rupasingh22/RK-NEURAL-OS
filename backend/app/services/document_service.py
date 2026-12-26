"""Knowledge Hub document metadata service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.schemas.common import PaginatedResponse
from app.schemas.document import DocumentCreateRequest, DocumentResponse


class DocumentService:
    """Manages user-scoped Knowledge Hub document metadata records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.documents = DocumentRepository(session)

    async def create_document(
        self, user: User, payload: DocumentCreateRequest
    ) -> DocumentResponse:
        doc = await self.documents.create(
            user_id=user.id,
            title=payload.title.strip(),
            file_name=payload.file_name.strip(),
            category=payload.category,
            mime_type=payload.mime_type.strip(),
            size_bytes=payload.size_bytes,
            indexed_chunks=payload.indexed_chunks,
            summary=payload.summary.strip(),
            tags=[t.strip().lower() for t in payload.tags if t.strip()],
        )
        await self.session.commit()
        await self.session.refresh(doc)
        return DocumentResponse.model_validate(doc)

    async def list_documents(
        self,
        user: User,
        category: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[DocumentResponse]:
        items, total = await self.documents.list_for_user(
            user_id=user.id,
            category=category,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[DocumentResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_document(
        self, user: User, document_id: UUID
    ) -> DocumentResponse:
        doc = await self.documents.get_for_user(user.id, document_id)
        if doc is None:
            raise NotFoundError("Document not found")
        return DocumentResponse.model_validate(doc)

    async def delete_document(self, user: User, document_id: UUID) -> None:
        doc = await self.documents.get_for_user(user.id, document_id)
        if doc is None:
            raise NotFoundError("Document not found")
        await self.documents.delete(doc)
        await self.session.commit()
