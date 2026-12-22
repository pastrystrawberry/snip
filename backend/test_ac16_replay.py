"""Manual replay tool for republishing the AC16 click-event fixture.

It connects to the configured RabbitMQ exchange and publishes every CSV event;
run only against an isolated test broker/database because the click worker will
write those events into PostgreSQL (unique event IDs make already-seen rows no-op).
"""

import asyncio
import csv
import json
import aio_pika

from app.messaging.connection import get_channel
from app.messaging.topology import CLICKS_EXCHANGE, CLICK_ROUTING_KEY


async def main():
    """Replay fixture rows as click events through the configured exchange."""
    channel = await get_channel()
    exchange = await channel.get_exchange(CLICKS_EXCHANGE)

    with open("ac16_events.csv", newline="") as file:
        events = list(csv.DictReader(file))

    for event in events:
        payload = {
            "url_id": int(event["url_id"]),
            "referrer": event["referrer"] or None,
            "user_agent": event["user_agent"],
            "country_code": event["country_code"] or None,
        }

        message_body = {
            "event_id": event["event_id"],
            "type": "click.recorded",
            "company_id": "1",
            "occurred_at": "2026-12-21T12:00:00+00:00",
            "payload": payload,
        }

        message = aio_pika.Message(
            body=json.dumps(message_body).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event["event_id"],
        )

        await exchange.publish(
            message,
            routing_key=CLICK_ROUTING_KEY,
            mandatory=True,
        )

    print(f"Replayed {len(events)} previously processed events.")

    await channel.close()


if __name__ == "__main__":
    asyncio.run(main())