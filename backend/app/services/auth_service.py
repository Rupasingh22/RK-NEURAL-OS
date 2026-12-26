"""Authentication, JWT issuance, and refresh token rotation service."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User
from app.repositories.agent_repository import AgentRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
)
from app.schemas.user import UserProfileResponse


class AuthService:
    """Handles user registration, login, token rotation, and logout."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.agents = AgentRepository(session)

    async def _issue_session(self, user: User) -> AuthSessionResponse:
        settings = get_settings()
        access_token = create_access_token(user.id, user.email)
        refresh_token, jti, expires_at = create_refresh_token(user.id)

        await self.users.store_refresh_token(
            user_id=user.id,
            token_jti=jti,
            token_hash=hash_refresh_token(refresh_token),
            expires_at=expires_at,
        )
        await self.session.commit()

        return AuthSessionResponse(
            user=UserProfileResponse.model_validate(user),
            tokens=TokenPairResponse(
                access_token=access_token,
                refresh_token=refresh_token,
                token_type="bearer",
                expires_in=settings.access_token_expire_minutes * 60,
            ),
        )

    async def register(self, payload: RegisterRequest) -> AuthSessionResponse:
        existing = await self.users.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists")

        user = await self.users.create_user(
            email=payload.email,
            full_name=payload.full_name.strip(),
            organization=payload.organization.strip() if payload.organization else None,
            hashed_password=hash_password(payload.password),
        )
        await self.agents.provision_defaults_for_user(user.id)
        return await self._issue_session(user)

    async def login(self, payload: LoginRequest) -> AuthSessionResponse:
        user = await self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password")
        if not user.is_active:
            raise UnauthorizedError("User account is inactive")

        return await self._issue_session(user)

    async def refresh(self, raw_refresh_token: str) -> AuthSessionResponse:
        payload = decode_token(raw_refresh_token, expected_type="refresh")
        jti = payload.get("jti")
        sub = payload.get("sub")
        if not isinstance(jti, str) or not isinstance(sub, str):
            raise UnauthorizedError("Malformed refresh token")

        record = await self.users.get_refresh_token_by_jti(jti)
        if record is None:
            raise UnauthorizedError("Refresh token not recognized")

        if record.revoked_at is not None:
            # Reuse of an already-rotated/revoked token triggers full session revocation
            await self.users.revoke_all_user_tokens(record.user_id)
            await self.session.commit()
            raise UnauthorizedError("Refresh token has been revoked")

        if record.expires_at <= datetime.now(timezone.utc):
            raise UnauthorizedError("Refresh token has expired")

        if record.token_hash != hash_refresh_token(raw_refresh_token):
            raise UnauthorizedError("Refresh token mismatch")

        try:
            user_uuid = UUID(sub)
        except ValueError as exc:
            raise UnauthorizedError("Malformed refresh token subject") from exc

        user = await self.users.get_by_id(user_uuid)
        if user is None or not user.is_active:
            raise UnauthorizedError("User account is inactive or missing")

        settings = get_settings()
        new_access = create_access_token(user.id, user.email)
        new_refresh, new_jti, new_expires = create_refresh_token(user.id)

        await self.users.revoke_refresh_token(record, replaced_by_jti=new_jti)
        await self.users.store_refresh_token(
            user_id=user.id,
            token_jti=new_jti,
            token_hash=hash_refresh_token(new_refresh),
            expires_at=new_expires,
        )
        await self.session.commit()

        return AuthSessionResponse(
            user=UserProfileResponse.model_validate(user),
            tokens=TokenPairResponse(
                access_token=new_access,
                refresh_token=new_refresh,
                token_type="bearer",
                expires_in=settings.access_token_expire_minutes * 60,
            ),
        )

    async def logout(
        self, user: User, raw_refresh_token: str | None = None
    ) -> None:
        if raw_refresh_token:
            try:
                payload = decode_token(raw_refresh_token, expected_type="refresh")
                jti = payload.get("jti")
                if isinstance(jti, str):
                    record = await self.users.get_refresh_token_by_jti(jti)
                    if (
                        record is not None
                        and record.user_id == user.id
                        and record.revoked_at is None
                    ):
                        await self.users.revoke_refresh_token(record)
                        await self.session.commit()
                        return
            except UnauthorizedError:
                # Expired or malformed refresh token on logout still revokes active sessions
                pass

        await self.users.revoke_all_user_tokens(user.id)
        await self.session.commit()
