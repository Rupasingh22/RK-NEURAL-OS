"""Health check response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response model for platform health verification."""

    status: Literal["healthy"] = Field(description="Operational status of the service")
    service: str = Field(description="Canonical service identity")
    version: str = Field(description="Running backend version")
    environment: str = Field(description="Active deployment environment")
    database: Literal["connected", "unavailable"] = Field(
        description="PostgreSQL connectivity status"
    )
    timestamp: datetime = Field(description="UTC timestamp of the health check")
