"""User and UserPreferences schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserPreferencesResponse(BaseModel):
    """Serialized per-user preferences."""

    model_config = ConfigDict(from_attributes=True)

    workspace_name: str
    default_priority: Literal["low", "normal", "high", "critical"]
    telemetry_mode: Literal["strict-local", "standard"]
    accent_theme: Literal["blue", "violet", "cyan"]
    compact_density: bool
    glass_effects: bool
    reduced_motion: bool
    default_provider_slot: str
    default_model_slot: str
    max_agent_hops: int
    require_verification_gate: bool
    strict_schema_validation: bool
    health_poll_seconds: int
    log_retention_days: int


class UserPreferencesUpdate(BaseModel):
    """Partial update payload for user preferences."""

    default_priority: Literal["low", "normal", "high", "critical"] | None = None
    telemetry_mode: Literal["strict-local", "standard"] | None = None
    accent_theme: Literal["blue", "violet", "cyan"] | None = None
    compact_density: bool | None = None
    glass_effects: bool | None = None
    reduced_motion: bool | None = None
    default_provider_slot: str | None = Field(default=None, min_length=1, max_length=120)
    default_model_slot: str | None = Field(default=None, min_length=1, max_length=120)
    max_agent_hops: int | None = Field(default=None, ge=1, le=50)
    require_verification_gate: bool | None = None
    strict_schema_validation: bool | None = None
    health_poll_seconds: int | None = Field(default=None, ge=10, le=300)
    log_retention_days: int | None = Field(default=None, ge=1, le=365)


class UserResponse(BaseModel):
    """Public user profile payload (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    organization: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserProfileResponse(UserResponse):
    """Authenticated user profile including preferences."""

    preferences: UserPreferencesResponse | None = None


class UserUpdateRequest(BaseModel):
    """Profile update payload for /users/me."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    organization: str | None = Field(default=None, max_length=120)
    preferences: UserPreferencesUpdate | None = None
