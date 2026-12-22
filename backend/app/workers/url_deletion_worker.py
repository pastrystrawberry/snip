
"""Consume expired Trash events and permanently delete URLs with matching tokens."""

import asyncio
import json
import logging

import aio_pika
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.messaging.connection import get_channel
from app.messaging.topology import (
    URL_DELETION_QUEUE,
    declare_topology,
)
from app.models import URL, Notification


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def process_deletion(message: aio_pika.IncomingMessage):
    """Permanently remove a URL only when its scheduled deletion token is current.

    The row lock serializes restoration against deletion. A missing row or a
    cleared/replaced token makes an old delayed message a harmless no-op. The
    worker explicitly deletes dependent notifications before deleting the URL.
    """
    async with message.process():
        event = json.loads(message.body.decode("utf-8"))
        payload = event["payload"]

        uid = payload["uid"]
        tenant_id = payload["tenant_id"]
        deletion_token = payload["deletion_token"]

        db: Session = SessionLocal()

        try:
            url = (
                db.query(URL)
                .filter(
                    URL.uid == uid,
                    URL.tenant_id == tenant_id
                )
                .with_for_update()
                .first()
            )

            if not url:
                logger.info("URL %s already deleted", uid)
                return

            if (
                url.deleted_at is None
                or url.deletion_token != deletion_token
            ):
                logger.info(
                    "Skipping stale deletion event for URL %s",
                    uid
                )
                return

            # Remove dependent notifications first.
            db.query(Notification).filter(
                Notification.url_id == url.id
            ).delete(synchronize_session=False)

            # URL clicks are removed through ON DELETE CASCADE.
            db.delete(url)
            db.commit()

            logger.info("Permanently deleted URL %s", uid)

        except Exception:
            db.rollback()
            logger.exception("URL deletion failed for %s", uid)
            raise

        finally:
            db.close()


async def main():
    """Declare deletion topology, consume final-expiry messages, and stay alive."""
    channel = await get_channel()

    await declare_topology(channel)

    queue = await channel.declare_queue(
        URL_DELETION_QUEUE,
        durable=True
    )

    await queue.consume(process_deletion)

    logger.info("URL deletion worker started")
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
