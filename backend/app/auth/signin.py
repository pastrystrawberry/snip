"""Credential-login HTTP route; delegates verification and session creation."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.auth.authschema import LoginRequest
from app.auth.authservice import login_users, create_user_session
router = APIRouter()
@router.post("/login", status_code=200)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate credentials, persist a refresh session, and return SNIP tokens."""
    try:
        user = login_users(data, db)

        tokens = create_user_session(user, db)

        return {
            "message": "Login successful",
            "user": {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "role": user.role.value,
                "tenant_id": user.tenant_id
            },
            **tokens
        }

    except ValueError:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials or inactive account"
        )