"""Document metadata repository."""

from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document


class DocumentRepository:
    """Data access methods for user-scoped Document metadata."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: UUID,
        title: str,
        file_name: str,
        category: str,
        mime_type: str,
        size_bytes: int,
        indexed_chunks: int,
        summary: str,
        tags: list[str],
    ) -> Document:
        document = Document(
            user_id=user_id,
            title=title,
            file_name=file_name,
            category=category,
            mime_type=mime_type,
            size_bytes=size_bytes,
            indexed_chunks=indexed_chunks,
            summary=summary,
            tags=tags,
        )
        self.session.add(document)
        await self.session.flush()
        return document

    async def list_for_user(
        self,
        user_id: UUID,
        category: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Document], int]:
        filters = [Document.user_id == user_id]
        if category and category != "All":
            filters.append(Document.category == category)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                Document.title.ilike(pattern)
                | Document.file_name.ilike(pattern)
                | Document.summary.ilike(pattern)
            )

        count_stmt = select(func.count(Document.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        sort_column = {
            "created_at": Document.created_at,
            "updated_at": Document.updated_at,
            "title": Document.title,
            "size_bytes": Document.size_bytes,
        }.get(sort_by, Document.created_at)
        order_fn = asc if sort_order == "asc" else desc

        stmt = (
            select(Document)
            .where(*filters)
            .order_by(order_fn(sort_column))
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(
        self, user_id: UUID, document_id: UUID
    ) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id, Document.user_id == user_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def delete(self, document: Document) -> None:
        await self.session.delete(document)
        await self.session.flush()
