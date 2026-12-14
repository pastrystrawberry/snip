
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import URL, URLClick


router = APIRouter()


@router.get("/{uid}")
def redirect_url(
    uid: str,
    request: Request,
    db: Session = Depends(get_db)
):
    url = db.query(URL).filter(
        URL.uid == uid
    ).first()

    if not url:
        raise HTTPException(404, "Short URL not found")

    if not url.is_active:
        raise HTTPException(410, "This URL is inactive")

    if url.expires_at and url.expires_at <= datetime.utcnow():
        raise HTTPException(410, "This URL has expired")

    # Increment click count
    url.clicks_count += 1

    # Record click
    click = URLClick(
        url_id=url.id,
        referrer=request.headers.get("referer"),
        user_agent=request.headers.get("user-agent"),
        country_code=None
    )

    db.add(click)
    db.commit()

    return RedirectResponse(
        url=url.original_url,
        status_code=302
    )
