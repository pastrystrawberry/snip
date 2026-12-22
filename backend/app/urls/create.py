
"""Validate workspace access and create random or custom short-link codes."""

import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, Workspace, WorkspaceMember, UserRole
from app.urls.urlschema import URLCreate, URLOut


router = APIRouter()


def generate_uid(length=7):
    """Generate a cryptographically random candidate short code."""
    characters = string.ascii_letters + string.digits
    return ''.join(
        secrets.choice(characters)
        for _ in range(length)
    )


@router.post("/", response_model=URLOut, status_code=201)
def create_url(
    data: URLCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Create a short link only for a workspace in the user's tenant and membership."""
    # Check workspace belongs to the user's tenant
    workspace = db.query(Workspace).filter(
        Workspace.id == data.workspace_id,
        Workspace.tenant_id == current_user.tenant_id
    ).first()

    if not workspace:
        raise HTTPException(404, "Workspace not found")

    # Check workspace membership
    membership = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == workspace.id,
        WorkspaceMember.user_id == current_user.id,
        WorkspaceMember.tenant_id == current_user.tenant_id
    ).first()

    if not membership:
        raise HTTPException(403, "Not a workspace member")

    if current_user.role == UserRole.viewer:
        raise HTTPException(403, "Viewers cannot create links")

    # Generate or validate alias
    if data.custom_alias:
        uid = data.custom_alias

        existing = db.query(URL).filter(
            URL.uid == uid
        ).first()

        if existing:
            raise HTTPException(409, "Alias already taken")

        is_custom = True

    else:
        uid = generate_uid()

        while db.query(URL).filter(URL.uid == uid).first():
            uid = generate_uid()

        is_custom = False

    new_url = URL(
        uid=uid,
        original_url=str(data.original_url),
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        workspace_id=workspace.id,
        is_custom_alias=is_custom,
        clicks_count=0,
        is_active=True,
        expires_at=data.expires_at,
        rate_limit_en=data.rate_limit_enabled,
        max_requests=data.max_requests,
        rate_limit_window=data.rate_limit_window
    )

    db.add(new_url)
    db.commit()
    db.refresh(new_url)

    return new_url
