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
                datetime.utcnow() + timedelta(hours=24)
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