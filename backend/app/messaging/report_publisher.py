"""Publish report IDs to the asynchronous report-build queue."""

import json
import aio_pika

from app.messaging.connection import get_channel

REPORTS_EXCHANGE = "snip.reports"
REPORTS_QUEUE = "reports.build"
REPORT_ROUTING_KEY = "report.build"


async def publish_report(report_id: int, tenant_id: int):
    """Publish the report ID and tenant ID to the durable report-build queue."""
    channel = await get_channel()

    exchange = await channel.declare_exchange(
        REPORTS_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
        durable=True
    )

    queue = await channel.declare_queue(
        REPORTS_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "snip.dead",
            "x-dead-letter-routing-key": "reports.build"
        }
    )

    await queue.bind(
        exchange,
        routing_key=REPORT_ROUTING_KEY
    )

    message = aio_pika.Message(
        body=json.dumps({
            "report_id": report_id,
            "tenant_id": tenant_id
        }).encode(),
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        content_type="application/json"
    )

    await exchange.publish(
        message,
        routing_key=REPORT_ROUTING_KEY
    )