"""User profile and preferences management service."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.user_preference import UserPreference
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserProfileResponse, UserUpdateRequest


class UserService:
    """Business logic for authenticated user profile operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    async def get_profile(self, user: User) -> UserProfileResponse:
        loaded = await self.users.get_by_id(user.id)
        return UserProfileResponse.model_validate(loaded or user)

    async def update_profile(
        self, user: User, payload: UserUpdateRequest
    ) -> UserProfileResponse:
        loaded = await self.users.get_by_id(user.id)
        target = loaded or user

        if payload.full_name is not None:
            target.full_name = payload.full_name.strip()
        if payload.organization is not None:
            target.organization = payload.organization.strip() or None

        if payload.preferences is not None:
            prefs = target.preferences
            if prefs is None:
                prefs = UserPreference(user_id=target.id)
                self.session.add(prefs)
                target.preferences = prefs

            updates = payload.preferences.model_dump(exclude_unset=True)
            for field, value in updates.items():
                setattr(prefs, field, value)

        await self.session.commit()
        await self.session.refresh(target, attribute_names=["preferences"])
        return UserProfileResponse.model_validate(target)

    async def delete_account(self, user: User) -> None:
        await self.users.delete_user(user)
        await self.session.commit()
