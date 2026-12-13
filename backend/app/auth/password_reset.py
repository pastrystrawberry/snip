
import hashlib
import secrets

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, AuthSession, PasswordResetCode
from app.auth.authschema import (
    ForgotPasswordRequest,
    ResetPasswordRequest
)
from app.core.email import send_password_reset_code
from app.core.security import hash_password


router = APIRouter(prefix="/auth", tags=["Password Reset"])


def generate_reset_code():
    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    return code, code_hash


@router.post("/forgot-password")
def forgot_password(
    data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(
        User.email == data.email
    ).first()

    generic_response = {
        "message": "If the account exists, a reset code will be sent."
    }

    if not user or not user.is_active:
        return generic_response

    now = datetime.now(timezone.utc)

    #to make  the prev unsed otp invavlid
    db.query(PasswordResetCode).filter(
        PasswordResetCode.user_id == user.id,
        PasswordResetCode.used_at.is_(None)
    ).update(
        {"used_at": now},
        synchronize_session=False
    )
    code, code_hash = generate_reset_code()

    reset_code = PasswordResetCode(
        user_id=user.id,
        code_hash=code_hash,
        expires_at=now + timedelta(minutes=10)
    )

    db.add(reset_code)
    db.commit()

    background_tasks.add_task(
        send_password_reset_code,
        user.email,
        code
    )

    return generic_response


@router.post("/reset-password")
def reset_password(
    data: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    code_hash = hashlib.sha256(
        data.reset_token.encode()
    ).hexdigest()

    now = datetime.now(timezone.utc)

    reset_code = (
        db.query(PasswordResetCode)
        .filter(
            PasswordResetCode.code_hash == code_hash,
            PasswordResetCode.used_at.is_(None),
            PasswordResetCode.expires_at > now
        )
        .with_for_update()
        .first()
    )

    if not reset_code:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired reset code"
        )

    user = db.query(User).filter(
        User.id == reset_code.user_id
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired reset code"
        )

    try:
        user.password_hash = hash_password(data.new_password)
        user.must_change_password = False
        user.password_expires_at = None

        reset_code.used_at = now

        db.query(AuthSession).filter(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None)
        ).update(
            {"revoked_at": now},
            synchronize_session=False
        )

        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not reset password"
        )
    return {
        "message": "Password reset successful. Please log in again."
    }
