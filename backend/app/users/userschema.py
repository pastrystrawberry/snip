"""Request and response contracts for tenant user administration."""

from pydantic import BaseModel, EmailStr, Field, ConfigDict
from datetime import datetime
from typing import Literal


from app.models import UserRole

class UserCreate(BaseModel):
    """Validate a new tenant user and one of the supported temp-password lifetimes."""
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: UserRole = UserRole.member
    password_expiry_hours: Literal[24, 36, 48] = 24


class UserUpdate(BaseModel):
    """Describe editable user fields; no general user-update route is mounted."""
    name: str | None = Field(default=None, max_length=100)
    role: str | None = None


class UserStatusUpdate(BaseModel):
    """Carry the active flag accepted by the admin status endpoint."""
    is_active: bool


class UserResponse(BaseModel):
    """Serialize a user including first-login password-expiry metadata."""
    id: int
    tenant_id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    must_change_password: bool
    password_expires_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
