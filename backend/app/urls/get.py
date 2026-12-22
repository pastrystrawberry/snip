
"""Read workspace-visible URLs and generate authenticated QR-code SVGs."""

import os
import logging
from io import BytesIO

import qrcode
from minio.error import MinioException
from qrcode.image.svg import SvgPathImage
from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from urllib3.exceptions import HTTPError as Urllib3HTTPError

from app.core.storage import upload_bytes
from app.database import get_db
from app.dependencies import get_current_user
from app.models import URL, WorkspaceMember
from app.urls.urlschema import URLList, URLOut


router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/{uid}/qr", name="get_url_qr")
def get_url_qr(
    uid: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Generate an authenticated SVG QR code and store a private MinIO copy."""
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

    public_base_url = os.getenv("PUBLIC_BASE_URL")
    short_url = (
        f"{public_base_url.rstrip('/')}/{url.uid}"
        if public_base_url
        else str(request.url_for("redirect_url", uid=url.uid))
    )

    qr_code = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4
    )
    qr_code.add_data(short_url)
    qr_code.make(fit=True)

    image = qr_code.make_image(image_factory=SvgPathImage)
    output = BytesIO()
    image.save(output)
    qr_svg = output.getvalue()
    object_name = f"tenants/{current_user.tenant_id}/qrcodes/{url.uid}.svg"
    try:
        upload_bytes(object_name, qr_svg, "image/svg+xml")
    except (MinioException, Urllib3HTTPError):
        logger.exception("Could not store QR code object %s", object_name)
        raise HTTPException(
            status_code=503,
            detail="QR code storage is temporarily unavailable"
        ) from None

    return Response(
        content=qr_svg,
        media_type="image/svg+xml",
        headers={
            "Content-Disposition": f'inline; filename="{url.uid}-qr.svg"'
        }
    )


@router.get("/", response_model=URLList)
def get_urls(
    page: int = 1,
    limit: int = 20,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Return a bounded page of URLs visible through the caller's workspace edges."""
    if page < 1 or limit < 1 or limit > 100:
        raise HTTPException(400, "Invalid pagination")

    query = db.query(URL).filter(
        URL.tenant_id == current_user.tenant_id
    )

    if workspace_id is not None:
        membership = db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == current_user.id,
            WorkspaceMember.tenant_id == current_user.tenant_id
        ).first()

        if not membership:
            raise HTTPException(403, "No workspace access")

        query = query.filter(URL.workspace_id == workspace_id)

    else:
        # Only show URLs from workspaces the user belongs to
        member_workspaces = db.query(
            WorkspaceMember.workspace_id
        ).filter(
            WorkspaceMember.user_id == current_user.id,
            WorkspaceMember.tenant_id == current_user.tenant_id
        )

        query = query.filter(
            URL.workspace_id.in_(member_workspaces)
        )

    total = query.count()

    urls = query.order_by(
        URL.created_at.desc()
    ).offset(
        (page - 1) * limit
    ).limit(limit).all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "urls": urls
    }


@router.get("/{uid}", response_model=URLOut)
def get_url(
    uid: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Fetch one URL only when it belongs to the caller's tenant and workspace access."""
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

    return url
