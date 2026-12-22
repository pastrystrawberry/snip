"""Create common event envelopes with a stable unique ID and tenant context."""

from datetime import datetime, timezone
from typing import Any

import ulid


def create_event(
    event_type: str,
    company_id: str,
    payload: dict[str, Any]
) -> dict[str, Any]:
    """Build the common event envelope used for routing and deduplication.

    The ULID event ID is persisted by consumers as an idempotency key; the
    company ID, event type, timestamp, and feature payload travel together so
    asynchronous workers can process messages without the original request.
    """

    return {
        "event_id": str(ulid.new()),
        "type": event_type,
        "company_id": company_id,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload
    }