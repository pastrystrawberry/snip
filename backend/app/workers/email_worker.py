"""Consume email jobs, update delivery state, and schedule timed retries or DLQ."""

import asyncio
import json
import logging
from datetime import datetime

import aio_pika
from sqlalchemy import update

from app.database import SessionLocal
from app.messaging.connection import get_channel, close_connection
from app.messaging.email_topology import (
    declare_email_topology,
    EMAIL_QUEUE,
    EMAIL_RETRY_EXCHANGE,
    EMAIL_RETRY_10S_KEY,
    EMAIL_RETRY_1M_KEY,
    EMAIL_RETRY_10M_KEY,
    EMAIL_DLX_EXCHANGE,
    EMAIL_DLQ_KEY,
)
from app.messaging.email_models import EmailJob
from app.core.email import _send_email

logger = logging.getLogger(__name__)

RETRY_KEYS = {
    1: EMAIL_RETRY_10S_KEY,
    2: EMAIL_RETRY_1M_KEY,
    3: EMAIL_RETRY_10M_KEY,
}


async def process_email(message: aio_pika.IncomingMessage):
    """Claim an email job, deliver it, and schedule staged retries on failure.

    The database status row is the worker's durable progress record. Retry
    queues provide 10-second, 1-minute, and 10-minute delays; after those
    retries the job is marked failed and the event is sent to the email DLQ.
    """
    async with message.process(requeue=False):
        event = json.loads(message.body.decode("utf-8"))
        event_id = event["event_id"]

        db = SessionLocal()

        try:
            job = db.query(EmailJob).filter(
                EmailJob.event_id == event_id
            ).with_for_update().first()

            if not job or job.status == "sent":
                return

            job.attempt_count += 1
            job.status = "sending"
            db.commit()

            try:
                await asyncio.to_thread(
                    _send_email,
                    job.recipient,
                    job.subject,
                    job.body,
                )

                job.status = "sent"
                job.sent_at = datetime.utcnow()
                job.last_error = None
                db.commit()

                logger.info("Email delivered: %s", event_id)

            except Exception as exc:
                job.last_error = str(exc)

                if job.attempt_count <= 3:
                    job.status = "retrying"
                    routing_key = RETRY_KEYS[job.attempt_count]
                    db.commit()

                    channel = await get_channel()
                    exchange = await channel.get_exchange(
                        EMAIL_RETRY_EXCHANGE
                    )

                    await exchange.publish(
                        aio_pika.Message(
                            body=message.body,
                            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            message_id=event_id,
                        ),
                        routing_key=routing_key,
                    )

                    logger.warning(
                        "Email attempt %s failed; scheduled retry.",
                        job.attempt_count,
                    )

                else:
                    job.status = "failed"
                    db.commit()

                    channel = await get_channel()
                    exchange = await channel.get_exchange(
                        EMAIL_DLX_EXCHANGE
                    )

                    await exchange.publish(
                        aio_pika.Message(
                            body=message.body,
                            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            message_id=event_id,
                        ),
                        routing_key=EMAIL_DLQ_KEY,
                    )

                    logger.error("Email moved to DLQ: %s", event_id)

        except Exception:
            db.rollback()
            logger.exception("Email worker processing failed")
            raise

        finally:
            db.close()


async def main():
    """Declare the email queues, set single-message prefetch, and consume jobs."""
    channel = await get_channel()
    _, queue, _, _ = await declare_email_topology(channel)
    await channel.set_qos(prefetch_count=1)
    logger.info("Email worker started")
    await queue.consume(process_email)

    await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        asyncio.run(close_connection())




