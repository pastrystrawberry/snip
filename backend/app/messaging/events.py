from datetime import datetime, timezone
from typing import Any

import ulid


def create_event(
    event_type: str,
    company_id: str,
    payload: dict[str, Any]
) -> dict[str, Any]:

    return {
        "event_id": str(ulid.new()),
        "type": event_type,
        "company_id": company_id,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload
    }