
"""Public tenant-registration route for creating the first workspace admin."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.authschema import RegisterRequest, RegisterResponse
from app.auth.authservice import register_admin
router = APIRouter()
@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db)
):
    """Validate the public registration payload and delegate the transaction."""
    try:
        user, tenant = register_admin(data, db)
        return {
            "message": "Registration successful",
            "user": user,
            "tenant": tenant
        }
    except ValueError as e:
        raise HTTPException(
            status_code=409,
            detail=str(e)
        )
