
"""Declare durable exchanges and queues for clicks, notifications, and URL deletion."""

import os

import aio_pika
from aio_pika import ExchangeType


CLICKS_EXCHANGE = "snip.clicks"
DLX_EXCHANGE = "snip.dlx"

CLICKS_QUEUE = "clicks.write"
CLICKS_DLQ = "clicks.write.dlq"
RETRY_QUEUE = "clicks.write.retry"

CLICK_ROUTING_KEY = "click.recorded"
DLQ_ROUTING_KEY = "clicks.write.dlq"
RETRY_ROUTING_KEY = "clicks.write.retry"

NOTIFICATIONS_EXCHANGE = "snip.notifications"
NOTIFICATIONS_QUEUE = "notifications.create"
NOTIFICATION_ROUTING_KEY = "notification.share"

# URL delayed deletion
URL_DELETION_EXCHANGE = "snip.url.deletion"
URL_DELETION_DELAY_QUEUE = "urls.deletion.delay"
URL_DELETION_QUEUE = "urls.deletion"
URL_DELETION_DLX = "snip.url.deletion.dlx"

URL_DELETION_ROUTING_KEY = "url.delete"
URL_DELETION_FINAL_ROUTING_KEY = "url.delete.final"

# Default: 30 days. Override with URL_TRASH_TTL_MS.
URL_TRASH_TTL_MS = int(
    os.getenv("URL_TRASH_TTL_MS", "2592000000")
)

MAX_RETRIES = 5
RETRY_DELAY = 5000


async def declare_topology(channel: aio_pika.abc.AbstractChannel):
    """Declare durable click, notification, retry, dead-letter, and trash queues.

    Direct exchanges make each routing key explicit. Click retry uses a
    TTL-backed queue; URL deletion uses a separate delay queue whose expiry
    dead-letters to the final deletion queue. Declarations are safe to repeat
    when an API process or worker reconnects.
    """
    notifications_exchange = await channel.declare_exchange(
        NOTIFICATIONS_EXCHANGE,
        ExchangeType.DIRECT,
        durable=True
    )

    notifications_queue = await channel.declare_queue(
        NOTIFICATIONS_QUEUE,
        durable=True
    )

    await notifications_queue.bind(
        notifications_exchange,
        routing_key=NOTIFICATION_ROUTING_KEY
    )

    clicks_exchange = await channel.declare_exchange(
        CLICKS_EXCHANGE,
        ExchangeType.DIRECT,
        durable=True
    )

    dlx_exchange = await channel.declare_exchange(
        DLX_EXCHANGE,
        ExchangeType.DIRECT,
        durable=True
    )

    dlq = await channel.declare_queue(
        CLICKS_DLQ,
        durable=True
    )

    await dlq.bind(
        dlx_exchange,
        routing_key=DLQ_ROUTING_KEY
    )

    retry_queue = await channel.declare_queue(
        RETRY_QUEUE,
        durable=True,
        arguments={
            "x-message-ttl": RETRY_DELAY,
            "x-dead-letter-exchange": CLICKS_EXCHANGE,
            "x-dead-letter-routing-key": CLICK_ROUTING_KEY
        }
    )

    await retry_queue.bind(
        dlx_exchange,
        routing_key=RETRY_ROUTING_KEY
    )

    clicks_queue = await channel.declare_queue(
        CLICKS_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": DLX_EXCHANGE,
            "x-dead-letter-routing-key": DLQ_ROUTING_KEY
        }
    )

    await clicks_queue.bind(
        clicks_exchange,
        routing_key=CLICK_ROUTING_KEY
    )

    # URL deletion exchanges
    url_deletion_exchange = await channel.declare_exchange(
        URL_DELETION_EXCHANGE,
        ExchangeType.DIRECT,
        durable=True
    )

    url_deletion_dlx = await channel.declare_exchange(
        URL_DELETION_DLX,
        ExchangeType.DIRECT,
        durable=True
    )

    # Final deletion queue
    url_deletion_queue = await channel.declare_queue(
        URL_DELETION_QUEUE,
        durable=True
    )

    await url_deletion_queue.bind(
        url_deletion_dlx,
        routing_key=URL_DELETION_FINAL_ROUTING_KEY
    )

    # Delay queue: expired messages move to the final queue.
    url_deletion_delay_queue = await channel.declare_queue(
        URL_DELETION_DELAY_QUEUE,
        durable=True,
        arguments={
            "x-message-ttl": URL_TRASH_TTL_MS,
            "x-dead-letter-exchange": URL_DELETION_DLX,
            "x-dead-letter-routing-key": URL_DELETION_FINAL_ROUTING_KEY
        }
    )

    await url_deletion_delay_queue.bind(
        url_deletion_exchange,
        routing_key=URL_DELETION_ROUTING_KEY
    )

    return clicks_exchange, clicks_queue
