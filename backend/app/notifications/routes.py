"""Recipient-scoped notification list and read-state API."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Notification, User, URL

router = APIRouter()


@router.get("/")
def list_notifications(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the signed-in recipient's latest notifications, never tenant-wide rows."""
    rows = db.query(Notification, User.name, URL.uid).join(
        User, User.id == Notification.actor_user_id
    ).join(
        URL, URL.id == Notification.url_id
    ).filter(
        Notification.tenant_id == current_user.tenant_id,
        Notification.recipient_user_id == current_user.id,
    ).order_by(Notification.created_at.desc()).limit(100).all()

    return [
        {
            "id": notification.id,
            "message": notification.message,
            "actor_name": actor_name,
            "url_uid": url_uid,
            "is_read": notification.is_read,
            "created_at": notification.created_at,
        }
        for notification, actor_name, url_uid in rows
    ]


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a notification read only when the caller is its recipient."""
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.tenant_id == current_user.tenant_id,
        Notification.recipient_user_id == current_user.id,
    ).first()

    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    notification.is_read = True
    db.commit()
    return {"id": notification.id, "is_read": notification.is_read}