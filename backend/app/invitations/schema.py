"""Validated input shapes for invitation creation and the not-yet-routed accept flow."""

from pydantic import BaseModel, EmailStr
from app.models import UserRole


class InvitationCreate(BaseModel):
    """Validate invitee email and requested non-admin role at the API boundary."""
    email: EmailStr
    role: UserRole


class InvitationAccept(BaseModel):
    """Describe intended invite acceptance input; no acceptance route consumes it yet."""
    token: str
    name: str
    password: str