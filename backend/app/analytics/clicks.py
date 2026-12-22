"""Tenant- and membership-scoped click analytics endpoint for short links."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, URLClick, WorkspaceMember
from app.urls.urlschema import URLAnalytics


router = APIRouter()


@router.get("/{url_id}", response_model=URLAnalytics)
def get_url_analytics(
    url_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Read click details only after tenant ownership and workspace membership checks."""
    url = db.query(URL).filter(
        URL.id == url_id,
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

    clicks = db.query(URLClick).filter(
        URLClick.url_id == url.id
    ).order_by(
        URLClick.clicked_at.desc()
    ).all()

    return {
        "url_id": url.id,
        "total_clicks": len(clicks),
        "clicks": clicks
    }
