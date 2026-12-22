"""Build UTF-8 CSV bytes from a tenant's persisted URL click records."""

import csv
from io import StringIO

from app.models import URLClick, URL


def generate_click_report(db, tenant_id: int) -> bytes:
    """Serialize tenant-filtered click rows as UTF-8 CSV bytes for MinIO upload."""
    output = StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "click_id",
        "short_code",
        "original_url",
        "clicked_at",
        "referrer",
        "user_agent",
        "country_code",
    ])

    rows = (
        db.query(URLClick, URL)
        .join(URL, URLClick.url_id == URL.id)
        .filter(URL.tenant_id == tenant_id)
        .order_by(URLClick.clicked_at.desc())
        .all()
    )

    for click, url in rows:
        writer.writerow([
            click.id,
            url.uid,
            url.original_url,
            click.clicked_at.isoformat() if click.clicked_at else "",
            click.referrer or "",
            click.user_agent or "",
            click.country_code or "",
        ])

    return output.getvalue().encode("utf-8")