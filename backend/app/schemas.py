from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel,EmailStr, ConfigDict, Field, HttpUrl

class UserRole(BaseModel):
    admin ="admin"
    coordinator="coordinator"
    member="member"
    viewer="viewer"
class BaseSchema(BaseModel):
    model_config=ConfigDict(from_attributes=True)
class TenantCreate(BaseModel):
    company_name:str
    domain_name:str
class TenantOut(BaseSchema):
    id:int
    company_name:str
    domain_name:str
    is_active:bool
    created_at: datetime
class SignupRequest(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(min_length=12)
    company_name: str
    domain_name: str
class SigninRequest(BaseModel):
    email: EmailStr
    password: str
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
class RefreshRequest(BaseModel):
    refresh_token: str
class LogoutRequest(BaseModel):
    refresh_token: str
class SetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=12)
class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
class UserCreate(BaseModel):
    name: str
    email: EmailStr
    role: UserRole
class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[UserRole] = None
class UserOut(BaseSchema):
    id: int
    tenant_id: int
    name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    must_change_password: bool
    created_at: datetime
class UserList(BaseModel):
    users: list[UserOut]
    total: int
class TemporaryPasswordResponse(BaseModel):
    user_id: int
    temporary_password: str
    expires_at: datetime
class URLCreate(BaseModel):
    original_url: HttpUrl
    custom_alias: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )
    expires_at: Optional[datetime] = None
class URLUpdate(BaseModel):
    original_url: Optional[HttpUrl] = None
    is_active: Optional[bool] = None
    expires_at: Optional[datetime] = None
class URLOut(BaseSchema): 
    id: int
    uid: str
    original_url: str
    user_id: int
    tenant_id: int
    is_custom_alias: bool
    clicks_count: int
    is_active: bool
    expires_at: Optional[datetime]
    created_at: datetime
class URLList(BaseModel):
    urls: list[URLOut]
    total: int
class ClickOut(BaseSchema):
    id: int
    url_id: int
    clicked_at: datetime
    referrer: Optional[str]
    country_code: Optional[str]
class URLAnalytics(BaseModel):
    url_id: int
    total_clicks: int
    clicks: list[ClickOut]
class AuditLogOut(BaseSchema):
    id: int
    tenant_id: int
    actor_user_id: Optional[int]
    action: str
    target_type: Optional[str]
    target_id: Optional[int]
    description: Optional[str]
    ip_address: Optional[str]
    created_at: datetime
class AuditLogList(BaseModel):
    logs: list[AuditLogOut]
    total: int
