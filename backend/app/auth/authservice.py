"""Coordinate auth persistence and security helpers for the auth routers.

The service owns tenant/user creation, credential checks, and refresh-session
rows; route modules translate expected service errors into HTTP responses.
Transactions are explicitly committed or rolled back here where appropriate.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Tenant, User, UserRole, AuthSession
from app.tenants.create import create_tenant
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)


def register_admin(data, db: Session):
    """Create the initial tenant and its administrator in one transaction.

    The domain and globally searched email are checked before rows are flushed;
    any exception rolls the session back so a partial tenant registration is
    not intentionally retained.
    """
    try:
        email = data.email.strip().lower()
        email_domain = email.rsplit("@", 1)[-1]
        company_domain = data.domain_name.strip().lstrip("@").lower()
        if email_domain != company_domain:
            raise ValueError("Use an email address from your company domain")

        existing_user = db.query(User).filter(
            func.lower(User.email) == email
        ).first()
        if existing_user:
            raise ValueError("Email already registered")
        tenant = create_tenant(
            company_name=data.company_name,
            domain_name=data.domain_name,
            db=db
        )
        user = User(
            name=data.name,
            email=email,
            password_hash=hash_password(data.password),
            tenant_id=tenant.id,
            role=UserRole.admin,
            is_active=True,
            must_change_password=False
        )
        db.add(user)
        db.commit()
        db.refresh(tenant)
        db.refresh(user)

        return user, tenant

    except Exception:
        db.rollback()
        raise


def register_users(data, db: Session, admin: User):
    """Create a tenant member with a generated, expiring first-login password.

    The caller must already be an admin. This service checks the admin's active
    tenant and email domain, rejects a second admin, hashes the temporary secret,
    and commits the user before returning the secret once to the API handler.
    """
    try:
        email = data.email.strip().lower()
        existing_user = db.query(User).filter(
            func.lower(User.email) == email
        ).first()

        if existing_user:
            raise ValueError("Email already registered")

        tenant = db.query(Tenant).filter(
            Tenant.id == admin.tenant_id
        ).first()
        if not tenant or not tenant.is_active:
            raise ValueError("Company is inactive")
        email_domain = email.rsplit("@", 1)[-1]
        company_domain = tenant.domain_name.strip().lstrip("@").lower()
        if email_domain != company_domain:
            raise ValueError("Only users with your company email domain can join")
        try:
            role= UserRole(data.role)
        except ValueError:
            raise ValueError("Invalid user role")
        if role == UserRole.admin:
            raise ValueError("Cannot create admin through this endpoint")
        temp_password = secrets.token_urlsafe(12)

        user = User(
            name=data.name,
            email=email,
            password_hash=hash_password(temp_password),
            tenant_id=admin.tenant_id,
            role=role,
            is_active=True,
            must_change_password=True,
            password_expires_at=(
                datetime.utcnow() + timedelta(hours=data.password_expiry_hours)
            )
        )

        db.add(user)
        db.commit()
        db.refresh(user)
        return user, temp_password
    except Exception:
        db.rollback()
        raise
from app.core.security import verify_password
def login_users(data, db: Session):
    """Validate credentials and current account/tenant state before session issue."""
    email = data.email.strip().lower()
    user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()
    if not user or not user.password_hash:
        raise ValueError("Invalid email or password")
    if not verify_password(data.password, user.password_hash):
        raise ValueError("Invalid email or password")
    if not user.is_active:
        raise ValueError("User account is inactive")
    if user.must_change_password and user.password_expires_at:
        password_expiry = user.password_expires_at
        if password_expiry.tzinfo is not None:
            password_expiry = password_expiry.replace(tzinfo=None)
        if password_expiry <= datetime.utcnow():
            raise ValueError("Temporary password has expired")
    tenant = db.query(Tenant).filter(
        Tenant.id == user.tenant_id
    ).first()
    if not tenant or not tenant.is_active:
        raise ValueError("Company account is inactive")
    return user


def revoke_refresh_token(
    refresh_token: str,
    user_id: int,
    db: Session
):
    """Revoke only the active refresh session matching this user and token hash."""
    token_hash = hashlib.sha256(
        refresh_token.encode("utf-8")
    ).hexdigest()

    session = db.query(AuthSession).filter(
        AuthSession.refresh_token_hash == token_hash,
        AuthSession.user_id == user_id,
        AuthSession.revoked_at.is_(None)
    ).first()

    if not session:
        return False

    session.revoked_at = datetime.utcnow()
    db.commit()

    return True
def create_user_session(user: User, db: Session):
    """Persist a hash of a random refresh token and return the raw token once.

    The access JWT is minted only after the session row is flushed. A database
    failure rolls back the session rather than returning an unpersisted refresh
    credential to the client.
    """
    refresh_token = secrets.token_urlsafe(64)
    now = datetime.now(timezone.utc)
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hashlib.sha256(
            refresh_token.encode("utf-8")
        ).hexdigest(),
        expires_at=(now + timedelta(days=7)).replace(tzinfo=None)
    )
    try:
        db.add(session)
        db.flush()
        access_token = create_access_token(user)
        db.commit()

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer"
        }
    except Exception:
        db.rollback()
        raise