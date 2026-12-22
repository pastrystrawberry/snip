"""Revoke the authenticated user's refresh session during logout."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.auth.authschema import LogoutRequest
from app.auth.authservice import revoke_refresh_token
router = APIRouter()
@router.post("/logout")
def logout(
    data: LogoutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Revoke the caller's supplied refresh session after bearer authentication."""

    revoked = revoke_refresh_token(
        data.refresh_token,
        current_user.id,
        db
    )
    if not revoked:
        raise HTTPException(
            status_code=401,
            detail="Invalid or already revoked refresh token"
        )
    return {
        "message": "Logout successful"
    }
