
"""Pydantic contracts for authentication requests and responses.

These models validate wire-level input independently from SQLAlchemy entities;
password length and reset-method constraints are enforced before service logic.
"""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict


#registration
class RegisterRequest(BaseModel):
    """Validate the public first-admin and tenant registration payload."""
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_name: str = Field(min_length=2, max_length=255)
    domain_name: str = Field(min_length=3, max_length=255)


class RegisteredUser(BaseModel):
    """Expose the safe subset of the newly created user row."""
    id: int
    name: str
    email: EmailStr
    role: str

    model_config = ConfigDict(from_attributes=True)


class RegisteredTenant(BaseModel):
    """Expose tenant identity returned from initial registration."""
    id: int
    company_name: str
    domain_name: str

    model_config = ConfigDict(from_attributes=True)


class RegisterResponse(BaseModel):
    """Shape the successful tenant-registration response."""
    message: str
    user: RegisteredUser
    tenant: RegisteredTenant

#login
class LoginRequest(BaseModel):
    """Accept email/password credentials for local SNIP authentication."""
    email: EmailStr
    password: str


class AuthUserResponse(BaseModel):
    """Describe the public user fields returned by authentication flows."""
    id: int
    name: str
    email: EmailStr
    role: str
    tenant_id: int

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    """Represent the SNIP access/refresh token pair returned to a client."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

#refresh token
class RefreshRequest(BaseModel):
    """Require a non-trivially sized opaque refresh credential in the body."""
    refresh_token: str = Field(min_length=20)


class RefreshResponse(BaseModel):
    """Represent a rotated SNIP token pair."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


#logout

class LogoutRequest(BaseModel):
    """Carry the refresh token that the authenticated user asks to revoke."""
    refresh_token: str


#password management
class ForgotPasswordRequest(BaseModel):
    """Validate the account email and allowed OTP/link recovery method."""
    email: EmailStr
    method: Literal["otp", "link"] = "otp"


class ResetPasswordRequest(BaseModel):
    """Validate a one-time reset secret and the replacement password."""
    reset_token: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    """Contract for changing a password; no matching route is currently registered."""
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

class GoogleCompleteRegistration(BaseModel):
    """Collect tenant details after Google identity verification is staged."""
    company_name: str = Field(min_length=2, max_length=255)
    domain_name: str = Field(min_length=3, max_length=255)
