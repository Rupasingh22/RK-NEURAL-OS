"""User, UserPreference, and RefreshToken repository."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_preference import UserPreference


class UserRepository:
    """Data access methods for users, preferences, and refresh tokens."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        stmt = (
            select(User)
            .options(selectinload(User.preferences))
            .where(User.id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        stmt = (
            select(User)
            .options(selectinload(User.preferences))
            .where(User.email == email.lower())
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_user(
        self,
        email: str,
        full_name: str,
        organization: str | None,
        hashed_password: str,
    ) -> User:
        user = User(
            email=email.lower(),
            full_name=full_name,
            organization=organization,
            hashed_password=hashed_password,
        )
        prefs = UserPreference(user=user)
        self.session.add(user)
        self.session.add(prefs)
        await self.session.flush()
        await self.session.refresh(user, attribute_names=["preferences"])
        return user

    async def delete_user(self, user: User) -> None:
        await self.session.delete(user)
        await self.session.flush()

    async def store_refresh_token(
        self,
        user_id: UUID,
        token_jti: str,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        record = RefreshToken(
            user_id=user_id,
            token_jti=token_jti,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_refresh_token_by_jti(self, jti: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_jti == jti)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke_refresh_token(
        self, token_record: RefreshToken, replaced_by_jti: str | None = None
    ) -> None:
        token_record.revoked_at = datetime.now(timezone.utc)
        if replaced_by_jti is not None:
            token_record.replaced_by_jti = replaced_by_jti
        await self.session.flush()

    async def revoke_all_user_tokens(self, user_id: UUID) -> None:
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
        await self.session.execute(stmt)
        await self.session.flush()
