
import asyncio
import json

import aio_pika
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import URL, URLClick

from app.messaging.connection import get_channel, close_connection
from app.messaging.topology import (
    declare_topology,
    DLX_EXCHANGE,
    RETRY_ROUTING_KEY,
    DLQ_ROUTING_KEY,
    MAX_RETRIES,
)


BATCH_SIZE = 200
BATCH_TIMEOUT = 1


async def handle_failed_batch(messages, channel):
    retry_exchange = await channel.get_exchange(DLX_EXCHANGE)

    for message in messages:
        headers = dict(message.headers or {})

        retry_count = int(headers.get("x-retry-count", 0)) + 1
        headers["x-retry-count"] = retry_count

        if retry_count >= MAX_RETRIES:
            routing_key = DLQ_ROUTING_KEY
            headers["failure_reason"] = (
                "Maximum retry attempts exceeded"
            )
        else:
            routing_key = RETRY_ROUTING_KEY

        retry_message = aio_pika.Message(
            body=message.body,
            headers=headers,
            content_type=message.content_type,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=message.message_id,
            correlation_id=message.correlation_id,
        )

        await retry_exchange.publish(
            retry_message,
            routing_key=routing_key,
            mandatory=True,
        )

        await message.ack()


async def process_batch(messages, channel):
    try:
        events = [
            json.loads(message.body.decode("utf-8"))
            for message in messages
        ]

        click_rows = [
            {
                "event_id": event["event_id"],
                "url_id": event["payload"]["url_id"],
                "referrer": event["payload"].get("referrer"),
                "user_agent": event["payload"].get("user_agent"),
                "country_code": event["payload"].get("country_code"),
            }
            for event in events
        ]

        db = SessionLocal()

        try:
            stmt = insert(URLClick).values(click_rows)

            stmt = stmt.on_conflict_do_nothing(
                index_elements=["event_id"]
            )

            result = db.execute(
                stmt.returning(URLClick.url_id)
            )

            inserted_url_ids = [
                row[0] for row in result.fetchall()
            ]

            for url_id in inserted_url_ids:
                db.query(URL).filter(
                    URL.id == url_id
                ).update(
                    {
                        URL.clicks_count:
                            URL.clicks_count + 1
                    },
                    synchronize_session=False,
                )

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

    except Exception:
        await handle_failed_batch(messages, channel)
        return

    for message in messages:
        await message.ack()


async def start_worker():
    channel = await get_channel()

    await channel.set_qos(
        prefetch_count=BATCH_SIZE
    )

    _, queue = await declare_topology(channel)

    print("Click writer started...")

    while True:
        batch = []

        message = await queue.get(
            timeout=BATCH_TIMEOUT,
            fail=False,
        )

        if message is None:
            continue

        batch.append(message)

        deadline = (
            asyncio.get_running_loop().time()
            + BATCH_TIMEOUT
        )

        while len(batch) < BATCH_SIZE:
            remaining = (
                deadline
                - asyncio.get_running_loop().time()
            )

            if remaining <= 0:
                break

            message = await queue.get(
                timeout=remaining,
                fail=False,
            )

            if message is None:
                break

            batch.append(message)

        await process_batch(batch, channel)


async def main():
    try:
        await start_worker()
    finally:
        await close_connection()


if __name__ == "__main__":
    asyncio.run(main())
