"""Authentication request and response schemas."""

from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserProfileResponse


class RegisterRequest(BaseModel):
    """New user registration payload."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    organization: str | None = Field(default=None, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Email/password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Refresh token rotation payload."""

    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    """Logout revocation payload."""

    refresh_token: str | None = Field(default=None)


class TokenPairResponse(BaseModel):
    """JWT access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthSessionResponse(BaseModel):
    """Authenticated session response returned on register/login/refresh."""

    user: UserProfileResponse
    tokens: TokenPairResponse
