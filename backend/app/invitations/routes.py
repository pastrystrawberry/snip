"""Admin endpoints to issue invitations and manually retry failed email jobs.

The module stores only invitation token hashes and delegates delivery to the
shared EmailJob/RabbitMQ flow. It currently has no route that consumes an invite.
"""

import hashlib
import os
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserRole, Invitation
from app.dependencies import get_current_user
from app.core.permissions import require_admin
from app.messaging.email_models import EmailJob
from app.messaging.events import create_event
from app.messaging.publisher import publish_email_event
from app.invitations.schema import InvitationCreate

router = APIRouter()


@router.post("/")
async def create_invitation(
    data: InvitationCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Create a hashed, expiring invitation and queue its email for an admin.

    The invitation and EmailJob are committed before AMQP publication. This
    module currently exposes creation and failed-email retry only; although an
    acceptance schema exists, no invitation-acceptance route is registered.
    """
    email = str(data.email).strip().lower()

    if data.role == UserRole.admin:
        raise HTTPException(400, "Cannot invite another admin")

    tenant_domain = (
        db.query(func.lower(User.email))
        .filter(User.id == admin.id)
        .scalar()
        .rsplit("@", 1)[-1]
    )

    if email.rsplit("@", 1)[-1] != tenant_domain:
        raise HTTPException(400, "Email must use your company domain")

    existing_user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if existing_user:
        raise HTTPException(409, "Email already registered")

    pending = db.query(Invitation).filter(
        Invitation.tenant_id == admin.tenant_id,
        func.lower(Invitation.email) == email,
        Invitation.accepted_at.is_(None),
        Invitation.expires_at > datetime.utcnow(),
    ).first()

    if pending:
        raise HTTPException(409, "An active invitation already exists")

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    invitation = Invitation(
        tenant_id=admin.tenant_id,
        email=email,
        role=data.role,
        token_hash=token_hash,
        expires_at=datetime.utcnow() + timedelta(hours=24),
        created_by=admin.id,
    )

    app_url = os.getenv("APP_URL", "http://localhost:8000")
    invite_link = f"{app_url}/invitations/accept?token={token}"

    event = create_event(
        "invitation.created",
        str(admin.tenant_id),
        {
            "recipient": email,
            "subject": "You're invited to SNIP",
            "body": (
                f"You have been invited to join SNIP.\n\n"
                f"Accept your invitation here:\n{invite_link}\n\n"
                f"This invitation expires in 24 hours."
            ),
        },
    )

    email_job = EmailJob(
        event_id=event["event_id"],
        recipient=email,
        subject="You're invited to SNIP",
        body=event["payload"]["body"],
        status="queued",
    )

    try:
        db.add_all([invitation, email_job])
        db.commit()
        db.refresh(invitation)
    except Exception:
        db.rollback()
        raise

    await publish_email_event(event)

    return {
        "message": "Invitation created",
        "invitation_id": invitation.id,
        "email": email,
        "status": "queued",
    }
@router.post("/email-jobs/{job_id}/retry")
async def retry_failed_email(
    job_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Reset a failed email job's counters and republish its existing event ID."""
    job = db.query(EmailJob).filter(
        EmailJob.id == job_id
    ).with_for_update().first()

    if not job:
        raise HTTPException(404, "Email job not found")

    if job.status != "failed":
        raise HTTPException(409, "Only failed emails can be retried")

    job.status = "queued"
    job.attempt_count = 0
    job.last_error = None
    job.sent_at = None

    db.commit()

    event = {"event_id": job.event_id}
    await publish_email_event(event)

    return {
        "message": "Email retry queued",
        "job_id": job.id,
        "status": job.status,
    }