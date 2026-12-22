import json
import aio_pika

from app.messaging.connection import get_channel

EMAIL_EXCHANGE = "snip.email"
EMAIL_QUEUE = "emails.send"
EMAIL_ROUTING_KEY = "email.invitation"


async def publish_invitation_email(payload: dict):
    channel = await get_channel()

    exchange = await channel.declare_exchange(
        EMAIL_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
        durable=True
    )

    await exchange.publish(
        aio_pika.Message(
            body=json.dumps(payload).encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        ),
        routing_key=EMAIL_ROUTING_KEY
    )