
import asyncio
import json
import logging

import aio_pika

from app.messaging.connection import get_channel
from app.messaging.topology import (
    declare_topology,
    CLICK_ROUTING_KEY,
    NOTIFICATION_ROUTING_KEY,
)

logger = logging.getLogger(__name__)

BUFFER_SIZE = 1000
PUBLISH_TIMEOUT = 1

local_buffer = asyncio.Queue(maxsize=BUFFER_SIZE)
buffer_overflow_count = 0

clicks_exchange = None
topology_lock = asyncio.Lock()


async def get_clicks_exchange():
    global clicks_exchange

    async with topology_lock:
        if clicks_exchange is None:
            channel = await get_channel()
            clicks_exchange, _ = await declare_topology(channel)

        return clicks_exchange


async def _publish(event: dict) -> None:
    exchange = await get_clicks_exchange()

    message = aio_pika.Message(
        body=json.dumps(event).encode("utf-8"),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event["event_id"],
    )

    await exchange.publish(
        message,
        routing_key=CLICK_ROUTING_KEY,
        mandatory=True,
    )


async def publish_event(event: dict) -> None:
    global buffer_overflow_count

    try:
        await asyncio.wait_for(
            _publish(event),
            timeout=PUBLISH_TIMEOUT,
        )

    except Exception:
        logger.exception(
            "RabbitMQ publish failed. Buffering click event."
        )

        try:
            local_buffer.put_nowait(event)

        except asyncio.QueueFull:
            buffer_overflow_count += 1
            logger.error(
                "Click buffer full. Event dropped. Total overflow: %s",
                buffer_overflow_count,
            )


async def flush_local_buffer() -> None:
    while True:
        event = await local_buffer.get()

        try:
            while True:
                try:
                    await _publish(event)
                    break

                except Exception:
                    logger.exception(
                        "Failed to republish buffered event. Retrying."
                    )
                    await asyncio.sleep(2)

        finally:
            local_buffer.task_done()
async def publish_notification_event(event: dict) -> None:
    channel = await get_channel()

    exchange = await channel.declare_exchange(
        "snip.notifications",
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )

    message = aio_pika.Message(
        body=json.dumps(event).encode("utf-8"),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event["event_id"],
    )

    await exchange.publish(
        message,
        routing_key=NOTIFICATION_ROUTING_KEY,
        mandatory=True,
    )
async def publish_email_event(event: dict, priority: int = 1) -> None:
    channel = await get_channel()

    exchange = await channel.declare_exchange(
        "snip.email",
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )

    message = aio_pika.Message(
        body=json.dumps(event).encode("utf-8"),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event["event_id"],
        priority=priority,
    )

    await exchange.publish(
        message,
        routing_key="email.send",
        mandatory=True,
    )