
"""Move an authorized URL to Trash and enqueue delayed permanent deletion."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, WorkspaceMember, UserRole
from app.messaging.events import create_event
from app.messaging.publisher import publish_url_deletion_event


router = APIRouter()


@router.delete("/{uid}")
async def delete_url(
    uid: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Move an authorized URL to Trash and enqueue its tokenized expiry event.

    The database commit precedes RabbitMQ publication so the redirect path stops
    immediately. If publication fails after commit, the row remains trashed but
    no delayed deletion is guaranteed; the handler does not use a transactional
    outbox.
    """
    url = db.query(URL).filter(
        URL.uid == uid,
        URL.tenant_id == current_user.tenant_id
    ).first()

    if not url:
        raise HTTPException(404, "URL not found")

    membership = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == url.workspace_id,
        WorkspaceMember.user_id == current_user.id,
        WorkspaceMember.tenant_id == current_user.tenant_id
    ).first()

    if not membership:
        raise HTTPException(403, "No workspace access")

    if current_user.role == UserRole.viewer:
        raise HTTPException(403, "Viewers cannot delete links")

    if (
        url.user_id != current_user.id
        and current_user.role not in (UserRole.admin, UserRole.coordinator)
    ):
        raise HTTPException(403, "Permission denied")

    if url.deleted_at is not None:
        raise HTTPException(409, "URL is already in Trash")

    # Mark URL as trashed.
    deletion_token = str(uuid.uuid4())

    url.deleted_at = datetime.now(timezone.utc)
    url.deletion_token = deletion_token

    db.commit()

    # Schedule permanent deletion.
    event = create_event(
        event_type="url.deletion.scheduled",
        company_id=str(url.tenant_id),
        payload={
            "uid": url.uid,
            "tenant_id": url.tenant_id,
            "deletion_token": deletion_token
        }
    )

    await publish_url_deletion_event(event)

    return {
        "message": "URL moved to Trash",
        "uid": url.uid,
        "deleted_at": url.deleted_at
    }
