
"""Manage one robust RabbitMQ connection/channel per application process."""

import os
import asyncio
from pathlib import Path
from urllib.parse import quote

import aio_pika
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

RABBITMQ_URL = os.getenv("RABBITMQ_URL")

connection = None
channel = None

connection_lock = asyncio.Lock()


async def get_channel():
    """Reuse a robust RabbitMQ connection and publisher-confirm channel.

    A lock prevents concurrent request/worker tasks from creating duplicate
    process-wide connections during reconnect. Callers still handle publish or
    consume failures at their feature boundary.
    """
    global connection, channel

    async with connection_lock:
        if connection is None or connection.is_closed:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            channel = None

        if channel is None or channel.is_closed:
            channel = await connection.channel(
                publisher_confirms=True
            )

        return channel


async def close_connection():
    """Close shared AMQP resources during worker or application shutdown."""
    global connection, channel

    if channel and not channel.is_closed:
        await channel.close()

    if connection and not connection.is_closed:
        await connection.close()

    channel = None
    connection = None
