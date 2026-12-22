
"""Restore a trashed URL by clearing the state checked by its delayed worker."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, WorkspaceMember, UserRole


router = APIRouter()


@router.post("/{uid}")
def restore_url(
    uid: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Restore an authorized trashed URL by clearing the token checked by its worker."""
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
        raise HTTPException(403, "Viewers cannot restore links")

    if (
        url.user_id != current_user.id
        and current_user.role not in (UserRole.admin, UserRole.coordinator)
    ):
        raise HTTPException(403, "Permission denied")

    if url.deleted_at is None:
        raise HTTPException(409, "URL is not in Trash")

    # Invalidate the pending deletion message.
    url.deleted_at = None
    url.deletion_token = None

    db.commit()

    return {
        "message": "URL restored successfully",
        "uid": url.uid
    }
