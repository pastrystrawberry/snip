from pydantic import BaseModel, EmailStr, Field, ConfigDict
from datetime import datetime


from app.models import UserRole

class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: UserRole = UserRole.member


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    role: str | None = None


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserResponse(BaseModel):
    id: int
    tenant_id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    must_change_password: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
