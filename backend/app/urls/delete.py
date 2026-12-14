
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, WorkspaceMember, UserRole


router = APIRouter()


@router.delete("/{uid}")
def delete_url(
    uid: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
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
        raise HTTPException(403, "Viewers cannot deactivate links")

    if (
        url.user_id != current_user.id
        and current_user.role not in (UserRole.admin, UserRole.coordinator)
    ):
        raise HTTPException(403, "Permission denied")

    url.is_active = False

    db.commit()

    return {
        "message": "URL deactivated successfully",
        "uid": url.uid
    }
