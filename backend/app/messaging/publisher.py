
"""Publish feature events to RabbitMQ and buffer transient click failures."""

import asyncio
import json
import logging

import aio_pika

from app.messaging.connection import get_channel
from app.messaging.topology import (
    declare_topology,
    CLICK_ROUTING_KEY,
    NOTIFICATION_ROUTING_KEY,
    URL_DELETION_EXCHANGE,
    URL_DELETION_ROUTING_KEY,
)


logger = logging.getLogger(__name__)

BUFFER_SIZE = 1000
PUBLISH_TIMEOUT = 1

local_buffer = asyncio.Queue(maxsize=BUFFER_SIZE)
buffer_overflow_count = 0

clicks_exchange = None
topology_lock = asyncio.Lock()


async def get_clicks_exchange():
    """Lazily declare shared click topology once per process under an async lock."""
    global clicks_exchange

    async with topology_lock:
        if clicks_exchange is None:
            channel = await get_channel()
            clicks_exchange, _ = await declare_topology(channel)

        return clicks_exchange


async def _publish(event: dict) -> None:
    """Publish one persistent click event with its event ID as AMQP message ID."""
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
    """Publish click events quickly, buffering transient failures in process RAM.

    This keeps redirects from waiting indefinitely for RabbitMQ. The bounded
    buffer retries while the process lives, but an overflow is logged and a
    process crash can lose buffered events; it is not a durable outbox.
    """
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
    """Retry buffered click events serially until publication succeeds."""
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
    """Publish a durable URL-share event to the notification exchange."""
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
    """Publish a durable email-job reference, with priority for reset messages."""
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


async def publish_url_deletion_event(event: dict) -> None:
    """Publish a durable delayed-deletion event after declaring its topology."""
    channel = await get_channel()

    # Ensure deletion exchanges and queues are declared.
    await declare_topology(channel)

    exchange = await channel.declare_exchange(
        URL_DELETION_EXCHANGE,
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
        routing_key=URL_DELETION_ROUTING_KEY,
        mandatory=True,
    )
