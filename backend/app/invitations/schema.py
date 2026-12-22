from pydantic import BaseModel, EmailStr
from app.models import UserRole


class InvitationCreate(BaseModel):
    email: EmailStr
    role: UserRole


class InvitationAccept(BaseModel):
    token: str
    name: str
    password: str