
import json
import asyncio
from contextlib import asynccontextmanager
import aio_pika
from fastapi import FastAPI
RABBITMQ_URL = RABBITMQ_URL = "amqp://biplav:%40Kod%402018@localhost:5672/"
async def process_order(message: aio_pika.IncomingMessage):
    async with message.process():
        event = json.loads(message.body)
        print("Received order event:", event)
        # Simulate email processing
        await asyncio.sleep(2)
        print(
            f"Sending email for order {event['order_id']}"
        )
@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await aio_pika.connect_robust(
        RABBITMQ_URL
    )
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=10)
    exchange = await channel.declare_exchange(
        "orders",
        aio_pika.ExchangeType.TOPIC,
        durable=True
    )
    queue = await channel.declare_queue(
        "notification_queue",
        durable=True
    )
    await queue.bind(
        exchange,
        routing_key="order.created"
    )
    await queue.consume(process_order)
    app.state.connection = connection
    yield
    await connection.close()
app = FastAPI(lifespan=lifespan)
@app.get("/health")
async def health():
    return {"status": "notification service running"}
