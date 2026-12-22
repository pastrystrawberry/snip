"""Validate URL ownership and viewer membership before publishing a share event."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, User, WorkspaceMember, UserRole
from app.messaging.events import create_event
from app.messaging.publisher import publish_notification_event

router = APIRouter()


@router.post("/{url_id}/share", status_code=202)
async def share_url(
    url_id: int,
    recipient_user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Queue a URL-share event only for its owner and an active workspace viewer."""
    url = db.query(URL).filter(
        URL.id == url_id,
        URL.tenant_id == current_user.tenant_id,
    ).first()

    if not url:
        raise HTTPException(404, "URL not found")

    if url.user_id != current_user.id:
        raise HTTPException(403, "Only the link creator can share this URL")

    recipient = db.query(User).filter(
        User.id == recipient_user_id,
        User.tenant_id == current_user.tenant_id,
        User.is_active.is_(True),
        User.role == UserRole.viewer,
    ).first()

    if not recipient:
        raise HTTPException(404, "Active viewer not found")

    membership = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == url.workspace_id,
        WorkspaceMember.user_id == recipient.id,
        WorkspaceMember.tenant_id == current_user.tenant_id,
    ).first()

    if not membership:
        raise HTTPException(403, "Viewer is not a member of this workspace")

    message = (
        f"{current_user.name} shared the link "
        f"{url.uid} with you."
    )

    event = create_event(
        event_type="url.shared",
        company_id=str(current_user.tenant_id),
        payload={
            "tenant_id": current_user.tenant_id,
            "recipient_user_id": recipient.id,
            "actor_user_id": current_user.id,
            "url_id": url.id,
            "message": message,
        },
    )

    await publish_notification_event(event)

    return {
        "message": "URL share notification queued",
        "event_id": event["event_id"],
    }