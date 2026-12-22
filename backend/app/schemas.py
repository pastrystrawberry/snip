"""Legacy/general Pydantic response definitions; feature routers use local schemas."""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel,EmailStr, ConfigDict, Field, HttpUrl

class UserRole(BaseModel):
    """Legacy role constants; active ORM role enum is defined in models.py."""
    admin ="admin"
    coordinator="coordinator"
    member="member"
    viewer="viewer"
class BaseSchema(BaseModel):
    """Legacy shared Pydantic base enabling ORM attribute serialization."""
    model_config=ConfigDict(from_attributes=True)
class TenantCreate(BaseModel):
    """Legacy tenant-create payload; registration currently uses authschema.RegisterRequest."""
    company_name:str
    domain_name:str
class TenantOut(BaseSchema):
    """Legacy tenant response shape retained for older API code."""
    id:int
    company_name:str
    domain_name:str
    is_active:bool
    created_at: datetime
class SignupRequest(BaseModel):
    """Legacy registration contract; active endpoint uses RegisterRequest."""
    name: str
    email: EmailStr
    password: str = Field(min_length=12)
    company_name: str
    domain_name: str
class SigninRequest(BaseModel):
    """Legacy login contract; active endpoint uses LoginRequest."""
    email: EmailStr
    password: str
class TokenResponse(BaseModel):
    """Legacy token response model matching the SNIP token pair shape."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
class RefreshRequest(BaseModel):
    """Legacy refresh input contract; active route uses authschema.RefreshRequest."""
    refresh_token: str
class LogoutRequest(BaseModel):
    """Legacy logout input contract; active route uses authschema.LogoutRequest."""
    refresh_token: str
class SetPasswordRequest(BaseModel):
    """Legacy password-change input; no matching change-password route is mounted."""
    new_password: str = Field(min_length=12)
class VerifyEmailRequest(BaseModel):
    """Legacy email-code verification shape; no corresponding route is mounted."""
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
class UserCreate(BaseModel):
    """Legacy user-create payload; active user route uses userschema.UserCreate."""
    name: str
    email: EmailStr
    role: UserRole
class UserUpdate(BaseModel):
    """Legacy user update shape; no general update route currently consumes it."""
    name: Optional[str] = None
    role: Optional[UserRole] = None
class UserOut(BaseSchema):
    """Legacy user response representation."""
    id: int
    tenant_id: int
    name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    must_change_password: bool
    created_at: datetime
class UserList(BaseModel):
    """Legacy paginated/list wrapper for users."""
    users: list[UserOut]
    total: int
class TemporaryPasswordResponse(BaseModel):
    """Legacy temporary-credential response shape."""
    user_id: int
    temporary_password: str
    expires_at: datetime
class URLCreate(BaseModel):
    """Legacy URL create contract; active route uses urls.urlschema.URLCreate."""
    original_url: HttpUrl
    custom_alias: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )
    expires_at: Optional[datetime] = None
class URLUpdate(BaseModel):
    """Legacy URL update contract; active route uses urls.urlschema.URLUpdate."""
    original_url: Optional[HttpUrl] = None
    is_active: Optional[bool] = None
    expires_at: Optional[datetime] = None
class URLOut(BaseSchema): 
    """Legacy URL representation retained for older modules."""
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
    """Legacy URL collection wrapper."""
    urls: list[URLOut]
    total: int
class ClickOut(BaseSchema):
    """Legacy click-row response with a reduced field set."""
    id: int
    url_id: int
    clicked_at: datetime
    referrer: Optional[str]
    country_code: Optional[str]
class URLAnalytics(BaseModel):
    """Legacy analytics response contract."""
    url_id: int
    total_clicks: int
    clicks: list[ClickOut]
class AuditLogOut(BaseSchema):
    """Legacy audit-entry output shape; no audit listing route is mounted."""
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
    """Legacy audit list wrapper retained for a future/read-side API."""
    logs: list[AuditLogOut]
    total: int
