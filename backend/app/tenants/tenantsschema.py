
"""Tenant request and response contracts used by tenant routes."""

from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


# Create tenant
class TenantCreate(BaseModel):
    """Validate fields required to create a tenant."""
    company_name: str = Field(min_length=2, max_length=255)
    domain_name: str = Field(min_length=3, max_length=255)


# Update tenant
class TenantUpdate(BaseModel):
    """Describe optional tenant metadata updates; no update route is mounted."""
    company_name: str | None = Field(default=None, max_length=255)
    domain_name: str | None = Field(default=None, max_length=255)


# Change tenant status
class TenantStatusUpdate(BaseModel):
    """Carry a tenant active-state change; current API uses DELETE to deactivate."""
    is_active: bool


# Tenant response
class TenantResponse(BaseModel):
    """Serialize tenant metadata without exposing ORM internals."""
    id: int
    company_name: str
    domain_name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
