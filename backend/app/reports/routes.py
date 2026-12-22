"""Authenticated report queue, status, and signed-download API."""

import hashlib
import secrets

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Report, ReportStatus
from app.messaging.report_publisher import publish_report
from app.urls.urlschema import ReportResponse, ReportDownloadResponse
from app.core.storage import generate_presigned_download_url


router = APIRouter()


@router.get("/", response_model=list[ReportResponse])
def list_reports(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """List recent reports only for the authenticated requester and tenant."""
    return db.query(Report).filter(
        Report.tenant_id == current_user.tenant_id,
        Report.requested_by == current_user.id,
    ).order_by(Report.created_at.desc()).limit(50).all()


@router.post(
    "/",
    response_model=ReportResponse,
    status_code=status.HTTP_202_ACCEPTED
)
async def create_report(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Persist a queued report before publishing the asynchronous build request."""
    report = Report(
        tenant_id=current_user.tenant_id,
        requested_by=current_user.id,
        status=ReportStatus.queued
    )

    db.add(report)
    db.commit()
    db.refresh(report)

    try:
        await publish_report(
            report_id=report.id,
            tenant_id=current_user.tenant_id
        )
    except Exception:
        db.delete(report)
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Report queue is temporarily unavailable"
        )

    return report


@router.get("/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Fetch one report only within both the caller's tenant and requester scope."""
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.tenant_id == current_user.tenant_id,
        Report.requested_by == current_user.id
    ).first()

    if not report:
        raise HTTPException(404, "Report not found")

    return report


@router.get(
    "/{report_id}/download",
    response_model=ReportDownloadResponse
)
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Return a short-lived MinIO URL only to the requesting user and tenant."""
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.tenant_id == current_user.tenant_id,
        Report.requested_by == current_user.id
    ).first()

    if not report:
        raise HTTPException(404, "Report not found")

    if report.status != ReportStatus.ready:
        raise HTTPException(409, "Report is not ready")

    now = datetime.now(timezone.utc)

    if not report.expires_at or report.expires_at <= now:
        raise HTTPException(410, "Report has expired")

    if not report.file_path:
        raise HTTPException(404, "Report file not found")

    download_url = generate_presigned_download_url(
        report.file_path,
        expires_seconds=3600
    )

    return {
        "download_url": download_url,
        "expires_at": min(
            report.expires_at,
            now + timedelta(hours=1)
        )
    }