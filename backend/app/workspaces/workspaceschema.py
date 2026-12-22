"""Validated workspace request and response contracts."""

from pydantic import BaseModel, Field, ConfigDict


class WorkspaceCreateRequest(BaseModel):
    """Validate workspace name and optional description for create/update routes."""
    name: str = Field(min_length=2, max_length=255)
    description: str | None = None


class WorkspaceResponse(BaseModel):
    """Serialize workspace identity, tenant, metadata, and archive state."""
    id: int
    tenant_id: int
    name: str
    description: str | None
    is_archived: bool

    model_config = ConfigDict(from_attributes=True)