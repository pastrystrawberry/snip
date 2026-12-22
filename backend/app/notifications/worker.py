import asyncio
import json
import logging

import aio_pika
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import Notification, AuditLog, User
from app.core.email import _send_email
from app.messaging.connection import get_channel, close_connection
from app.messaging.topology import (
    declare_topology,
    NOTIFICATIONS_QUEUE,
)

logger = logging.getLogger(__name__)


async def process_message(message):
    event = json.loads(message.body.decode("utf-8"))
    payload = event["payload"]

    db = SessionLocal()

    try:
        recipient = db.query(User).filter(
            User.id == payload["recipient_user_id"],
            User.tenant_id == payload["tenant_id"],
            User.is_active.is_(True),
        ).first()

        if recipient is None:
            raise ValueError("Notification recipient not found or inactive")

        notification_stmt = (
            insert(Notification)
            .values(
                event_id=event["event_id"],
                tenant_id=payload["tenant_id"],
                recipient_user_id=recipient.id,
                actor_user_id=payload["actor_user_id"],
                url_id=payload["url_id"],
                message=payload["message"],
            )
            .on_conflict_do_nothing(
                index_elements=["event_id"]
            )
            .returning(Notification.id)
        )

        result = db.execute(notification_stmt)
        notification_id = result.scalar_one_or_none()

        audit_stmt = (
            insert(AuditLog)
            .values(
                event_id=event["event_id"],
                tenant_id=payload["tenant_id"],
                actor_user_id=payload["actor_user_id"],
                action="url.shared",
                target_type="url",
                target_id=payload["url_id"],
                description=payload["message"],
            )
            .on_conflict_do_nothing(
                index_elements=["event_id"]
            )
        )

        db.execute(audit_stmt)
        db.commit()

        if notification_id is not None:
            _send_email(
                recipient.email,
                "A link was shared with you on SNIP",
                payload["message"],
            )
            logger.info("Notification and email sent for event %s", event["event_id"])
        else:
            logger.info("Duplicate notification event ignored: %s", event["event_id"])

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


async def start_worker():
    channel = await get_channel()
    await channel.set_qos(prefetch_count=10)

    await declare_topology(channel)
    queue = await channel.get_queue(NOTIFICATIONS_QUEUE)

    print("Notification worker started...")

    async with queue.iterator() as queue_iter:
        async for message in queue_iter:
            async with message.process(requeue=True):
                await process_message(message)


async def main():
    try:
        await start_worker()
    finally:
        await close_connection()


if __name__ == "__main__":
    asyncio.run(main())