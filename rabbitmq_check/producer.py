import asyncio
import json
import uuid
import aio_pika
RABBITMQ_URL = "amqp://biplav:%40Kod%402018@localhost:5672/"
async def main():
    connection = await aio_pika.connect_robust(
        RABBITMQ_URL
    )
    channel = await connection.channel()
    exchange = await channel.declare_exchange(
        "orders",
        aio_pika.ExchangeType.TOPIC,
        durable=True
    )
    try:
        while True:
            event = {
                "event_id": str(uuid.uuid4()),
                "event_type": "order.created",
                "order_id": str(uuid.uuid4()),
                "product": "Laptop",
                "quantity": 1
            }
            message = aio_pika.Message(
                body=json.dumps(event).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            await exchange.publish(
                message,
                routing_key="order.created"
            )
            print("Published:", event)
            await asyncio.sleep(3)
    finally:
        await connection.close()
asyncio.run(main())