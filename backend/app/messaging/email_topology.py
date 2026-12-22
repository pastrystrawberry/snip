"""Declare the durable email queue, timed retries, and terminal dead-letter queue."""

import aio_pika
from aio_pika import ExchangeType

EMAIL_EXCHANGE = "snip.email"
EMAIL_RETRY_EXCHANGE = "snip.email.retry"
EMAIL_DLX_EXCHANGE = "snip.email.dlx"

EMAIL_QUEUE = "emails.send"
EMAIL_RETRY_10S = "emails.retry.10s"
EMAIL_RETRY_1M = "emails.retry.1m"
EMAIL_RETRY_10M = "emails.retry.10m"
EMAIL_DLQ = "email.dlq"

EMAIL_ROUTING_KEY = "email.send"
EMAIL_RETRY_10S_KEY = "email.retry.10s"
EMAIL_RETRY_1M_KEY = "email.retry.1m"
EMAIL_RETRY_10M_KEY = "email.retry.10m"
EMAIL_DLQ_KEY = "email.failed"


async def declare_email_topology(channel: aio_pika.abc.AbstractChannel):
    """Declare priority email delivery, three TTL retry queues, and a terminal DLQ."""
    exchange = await channel.declare_exchange(
        EMAIL_EXCHANGE, ExchangeType.DIRECT, durable=True
    )
    retry_exchange = await channel.declare_exchange(
        EMAIL_RETRY_EXCHANGE, ExchangeType.DIRECT, durable=True
    )
    dlx_exchange = await channel.declare_exchange(
        EMAIL_DLX_EXCHANGE, ExchangeType.DIRECT, durable=True
    )

    main_queue = await channel.declare_queue(
    EMAIL_QUEUE,
    durable=True,
    arguments={"x-max-priority": 10}
    )
    await main_queue.bind(exchange, routing_key=EMAIL_ROUTING_KEY)

    retry_configs = [
        (EMAIL_RETRY_10S, 10_000, EMAIL_RETRY_10S_KEY),
        (EMAIL_RETRY_1M, 60_000, EMAIL_RETRY_1M_KEY),
        (EMAIL_RETRY_10M, 600_000, EMAIL_RETRY_10M_KEY),
    ]

    for queue_name, delay, routing_key in retry_configs:
        queue = await channel.declare_queue(
            queue_name,
            durable=True,
            arguments={
                "x-message-ttl": delay,
                "x-dead-letter-exchange": EMAIL_EXCHANGE,
                "x-dead-letter-routing-key": EMAIL_ROUTING_KEY,
            },
        )
        await queue.bind(retry_exchange, routing_key=routing_key)

    dlq = await channel.declare_queue(EMAIL_DLQ, durable=True)
    await dlq.bind(dlx_exchange, routing_key=EMAIL_DLQ_KEY)

    return exchange, main_queue, retry_exchange, dlx_exchange