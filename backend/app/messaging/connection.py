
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
    global connection, channel

    if channel and not channel.is_closed:
        await channel.close()

    if connection and not connection.is_closed:
        await connection.close()

    channel = None
    connection = None
