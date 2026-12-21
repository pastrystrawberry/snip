
import json
import uuid
from contextlib import asynccontextmanager

import aio_pika
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

RABBITMQ_URL = RABBITMQ_URL = "amqp://biplav:%40Kod%402018@localhost:5672/"


@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await aio_pika.connect_robust(
        RABBITMQ_URL
    )

    channel = await connection.channel()

    exchange = await channel.declare_exchange(
        "orders",
        aio_pika.ExchangeType.TOPIC,
        durable=True
    )

    app.state.exchange = exchange

    yield

    await connection.close()


app = FastAPI(lifespan=lifespan)


class OrderCreate(BaseModel):
    product: str
    quantity: int


@app.post("/orders")
async def create_order(order: OrderCreate):

    order_id = str(uuid.uuid4())

    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "order.created",
        "order_id": order_id,
        "product": order.product,
        "quantity": order.quantity
    }

    message = aio_pika.Message(
        body=json.dumps(event).encode(),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT
    )

    try:
        await app.state.exchange.publish(
            message,
            routing_key="order.created",
            mandatory=True
        )
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Unable to publish order event"
        )

    return {
        "order_id": order_id,
        "status": "order accepted"
    }
