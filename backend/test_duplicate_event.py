"""Manual idempotency probe that publishes the same click event twice.

Observe the click writer and database to verify the unique event ID suppresses
the second insert/count increment; this script requires a test RabbitMQ broker.
"""

import asyncio
import json
import aio_pika
import ulid
event_id=str(ulid.new())

from app.messaging.connection import get_channel
from app.messaging.topology import (
    CLICKS_EXCHANGE,
    CLICK_ROUTING_KEY,
)

async def main():
    """Publish one identical event twice to exercise consumer deduplication."""
    channel = await get_channel()

    exchange = await channel.get_exchange(CLICKS_EXCHANGE)

    event = {
        "event_id": event_id,
        "type": "click.recorded",
        "company_id": "1",
        "occurred_at": "2026-12-21T12:00:00+00:00",
        "payload": {
            "url_id": 12,
            "referrer": None,
            "user_agent": "AC15-Test",
            "country_code": None,
        },
    }

    message = aio_pika.Message(
        body=json.dumps(event).encode(),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event["event_id"],
    )

    await exchange.publish(
        message,
        routing_key=CLICK_ROUTING_KEY,
        mandatory=True,
    )

    await exchange.publish(
        message,
        routing_key=CLICK_ROUTING_KEY,
        mandatory=True,
    )

    print("Published the same event twice.")

    await channel.close()


if __name__ == "__main__":
    asyncio.run(main())