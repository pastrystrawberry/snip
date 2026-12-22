"""Resolve public short codes, apply optional rate limits, publish clicks, and redirect."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import URL
from app.rate_limiter.rate_limiter import rate_limit
from app.messaging.events import create_event
from app.messaging.publisher import publish_event


router = APIRouter()


@rate_limit()
async def _record_redirect(
    url: URL,
    request: Request,
    db: Session,
) -> RedirectResponse:
    """Publish click telemetry before returning the destination redirect."""

    event = create_event(
        event_type="click.recorded",
        company_id=str(url.tenant_id),
        payload={
            "url_id": url.id,
            "referrer": request.headers.get("referer"),
            "user_agent": request.headers.get("user-agent"),
            "country_code": None,
        }
    )

    await publish_event(event)

    return RedirectResponse(
        url=url.original_url,
        status_code=302
    )


@router.get("/{uid}")
async def redirect_url(
    uid: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """Resolve a public short code and reject trashed, inactive, or expired links."""
    url = db.query(URL).filter(
        URL.uid == uid
    ).first()

    if not url:
        raise HTTPException(404, "Short URL not found")

    if url.deleted_at is not None:
        raise HTTPException(410, "This URL is in Trash")

    if not url.is_active:
        raise HTTPException(410, "This URL is inactive")

    if url.expires_at and url.expires_at <= datetime.utcnow():
        raise HTTPException(410, "This URL has expired")

    return await _record_redirect(
        url=url,
        request=request,
        db=db
    )