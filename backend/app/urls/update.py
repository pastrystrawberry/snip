
"""Update URL fields after tenant, workspace, role, and ownership validation."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, WorkspaceMember, UserRole
from app.urls.urlschema import URLUpdate, URLOut


router = APIRouter()


@router.patch("/{uid}", response_model=URLOut)
def update_url(
    uid: str,
    data: URLUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Apply only supplied fields after tenant, membership, role, and ownership checks."""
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
        raise HTTPException(403, "Viewers cannot update links")

    if (
        url.user_id != current_user.id
        and current_user.role not in (UserRole.admin, UserRole.coordinator)
    ):
        raise HTTPException(403, "Permission denied")

    update_data = data.model_dump(exclude_unset=True)

    if "original_url" in update_data and update_data["original_url"] is not None:
        update_data["original_url"] = str(update_data["original_url"])

    for key, value in update_data.items():
        if key == "rate_limit_enabled":
            url.rate_limit_en = value
        else:
            setattr(url, key, value)

    db.commit()
    db.refresh(url)

    return url
