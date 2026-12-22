
"""Issue and consume one-time password-reset secrets.

Reset values are hashed before persistence and expire quickly; email delivery
uses either the email worker (OTP) or a FastAPI background task (link), so the
two supported methods have different reliability boundaries.
"""

import hashlib
import os
import secrets

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, AuthSession, PasswordResetCode
from app.auth.authschema import (
    ForgotPasswordRequest,
    ResetPasswordRequest
)
from app.core.email import send_password_reset_link
from app.core.security import hash_password

from app.messaging.events import create_event
from app.messaging.email_models import EmailJob
from app.messaging.publisher import publish_email_event


router = APIRouter(prefix="/auth", tags=["Password Reset"])


def generate_reset_code():
    """Generate a six-digit OTP and its SHA-256 storage digest."""
    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    return code, code_hash


def generate_reset_link_token():
    """Generate a high-entropy URL token and its SHA-256 storage digest."""
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return token, token_hash


@router.post("/forgot-password")
async def forgot_password(
    data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Issue a generic-response reset flow without disclosing account existence.

    Previous unused hashes are invalidated; the new OTP or link token is stored
    only as a digest and expires after ten minutes. OTP delivery uses RabbitMQ,
    while link delivery is attached to FastAPI's in-process background task.
    """
    user = db.query(User).filter(
        func.lower(User.email) == str(data.email).strip().lower()
    ).first()

    generic_response = {
        "message": "If the account exists, password reset instructions will be sent."
    }

    if not user or not user.is_active:
        return generic_response

    now = datetime.now(timezone.utc)

    # Invalidate previous unused reset codes.
    db.query(PasswordResetCode).filter(
        PasswordResetCode.user_id == user.id,
        PasswordResetCode.used_at.is_(None)
    ).update(
        {"used_at": now},
        synchronize_session=False
    )

    if data.method == "link":
        reset_token, code_hash = generate_reset_link_token()
    else:
        reset_token, code_hash = generate_reset_code()

    reset_code = PasswordResetCode(
        user_id=user.id,
        code_hash=code_hash,
        expires_at=now + timedelta(minutes=10)
    )

    db.add(reset_code)

    if data.method == "link":
        db.commit()

        frontend_url = os.getenv(
            "FRONTEND_URL",
            "http://localhost:5173"
        ).rstrip("/")

        reset_link = (
            f"{frontend_url}/?"
            f"{urlencode({'reset_token': reset_token})}"
        )

        background_tasks.add_task(
            send_password_reset_link,
            user.email,
            reset_link
        )

    else:
        event = create_event(
            "password.reset.otp",
            str(user.tenant_id),
            {
                "recipient": user.email,
                "subject": "Password reset code",
                "body": (
                    f"Your password reset code is {reset_token}.\n\n"
                    "It expires in 10 minutes and can only be used once."
                )
            }
        )

        email_job = EmailJob(
            event_id=event["event_id"],
            recipient=user.email,
            subject="Password reset code",
            body=event["payload"]["body"],
            status="queued"
        )

        db.add(email_job)
        db.commit()

        # OTP gets highest priority.
        await publish_email_event(event, priority=10)

    return generic_response


@router.post("/reset-password")
def reset_password(
    data: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    """Consume one unexpired reset hash under a row lock and revoke old sessions."""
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
