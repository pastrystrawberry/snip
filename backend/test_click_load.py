"""Manual click-publisher load probe that emits 500 synthetic broker events.

This is not a unit test: it requires RabbitMQ and a consumer, and its hard-coded
URL ID must belong to a disposable test database to avoid polluting analytics.
"""

import asyncio
import json
from datetime import datetime, timezone

import aio_pika
import ulid

from app.messaging.connection import get_channel, close_connection
from app.messaging.topology import CLICKS_EXCHANGE, CLICK_ROUTING_KEY


async def main():
    """Publish 500 synthetic click events to exercise a test consumer's throughput."""
    channel = await get_channel()
    exchange = await channel.get_exchange(CLICKS_EXCHANGE)

    for i in range(500):
        event_id = str(ulid.new())

        event = {
            "event_id": event_id,
            "type": "click.recorded",
            "company_id": "1",
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "url_id": 12,
                "referrer": None,
                "user_agent": "AC15-Crash-Test",
                "country_code": None,
            },
        }

        message = aio_pika.Message(
            body=json.dumps(event).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event_id,
        )

        await exchange.publish(
            message,
            routing_key=CLICK_ROUTING_KEY,
            mandatory=True,
        )

    print("Published 500 unique click events.")
    await close_connection()


if __name__ == "__main__":
    asyncio.run(main())