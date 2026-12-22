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

MAX_RETRIES = 5
RETRY_DELAY = 5000


async def declare_topology(channel: aio_pika.abc.AbstractChannel):
    notifications_exchange = await channel.declare_exchange(
        NOTIFICATIONS_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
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

    # Final dead-letter queue
    dlq = await channel.declare_queue(
        CLICKS_DLQ,
        durable=True
    )

    await dlq.bind(
        dlx_exchange,
        routing_key=DLQ_ROUTING_KEY
    )

    # Retry queue: messages return to the main queue after 5 seconds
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

    # Main work queue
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

    return clicks_exchange, clicks_queue