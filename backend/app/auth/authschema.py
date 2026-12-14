
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict


#registration
class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_name: str = Field(min_length=2, max_length=255)
    domain_name: str = Field(min_length=3, max_length=255)


class RegisteredUser(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str

    model_config = ConfigDict(from_attributes=True)


class RegisteredTenant(BaseModel):
    id: int
    company_name: str
    domain_name: str

    model_config = ConfigDict(from_attributes=True)


class RegisterResponse(BaseModel):
    message: str
    user: RegisteredUser
    tenant: RegisteredTenant

#login
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthUserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str
    tenant_id: int

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

#refresh token
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


#logout

class LogoutRequest(BaseModel):
    refresh_token: str


#password management
class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    method: Literal["otp", "link"] = "otp"


class ResetPasswordRequest(BaseModel):
    reset_token: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

class GoogleCompleteRegistration(BaseModel):
    company_name: str = Field(min_length=2, max_length=255)
    domain_name: str = Field(min_length=3, max_length=255)
