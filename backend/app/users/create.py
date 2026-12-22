
"""Admin-only API for tenant users and one-time temporary passwords."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.dependencies import get_current_user
from app.core.permissions import require_admin
from app.users.userschema import UserCreate
from app.auth.authservice import register_users
router = APIRouter()
@router.post("/")
def create_user(
    data: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    """Admin-only API boundary for creating a tenant user and one-time password."""
    try:
        user, temp_password = register_users(
            data,
            db,
            admin
        )
        return {
            "message": "User created successfully",
            "user_id": user.id,
            "email": user.email,
            "temporary_password": temp_password,
            "password_expires_at": user.password_expires_at,
            "password_expiry_hours": data.password_expiry_hours,
        }
    except ValueError as e:
        raise HTTPException(
            status_code=409,
            detail=str(e)
        )
