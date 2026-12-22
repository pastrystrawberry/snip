
"""Validate and rotate opaque refresh credentials into new SNIP token pairs."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuthSession, User, Tenant
from app.core.security import create_access_token
from app.auth.authschema import RefreshRequest, RefreshResponse
router = APIRouter()
REFRESH_TOKEN_EXPIRE_DAYS = 7
def hash_refresh_token(token: str) -> str:
    """Derive the lookup value stored in the database from a bearer refresh token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
@router.post(
    "/refresh",
    response_model=RefreshResponse,
    status_code=status.HTTP_200_OK
)
def refresh_access_token(
    data: RefreshRequest,
    db: Session = Depends(get_db)
):
    """Validate, rotate, and persist a refresh session before returning new tokens.

    The opaque raw refresh token is never looked up directly: its SHA-256 digest
    must match an unrevoked, unexpired session. The same row receives the next
    digest and expiry, making the previous refresh token unusable after commit.
    """
    now = datetime.now(timezone.utc)

    token_hash = hash_refresh_token(data.refresh_token)

    session = db.query(AuthSession).filter(
        AuthSession.refresh_token_hash == token_hash
    ).first()

    if not session:
        raise HTTPException(
            status_code=401,
            detail="Invalid refresh token"
        )

    if session.revoked_at is not None:
        raise HTTPException(
            status_code=401,
            detail="Refresh session has been revoked"
        )

    expires_at = session.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        raise HTTPException(
            status_code=401,
            detail="Refresh token has expired"
        )

    # Retrieve user using the session's user_id
    user = db.query(User).filter(
        User.id == session.user_id
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User account is inactive or unavailable"
        )

    # Retrieve tenant through user
    tenant = db.query(Tenant).filter(
        Tenant.id == user.tenant_id
    ).first()

    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=403,
            detail="Tenant account is inactive"
        )

    # Generate new access token
    new_access_token = create_access_token(user)

    # Rotate refresh token
    new_refresh_token = secrets.token_urlsafe(64)

    session.refresh_token_hash = hash_refresh_token(
        new_refresh_token
    )
    session.expires_at = now + timedelta(
        days=REFRESH_TOKEN_EXPIRE_DAYS
    )
    db.commit()
    return RefreshResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer"
    )
