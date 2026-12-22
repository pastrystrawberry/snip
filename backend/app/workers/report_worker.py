
"""Claim queued reports, generate tenant CSVs, upload them, and retry failures."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import aio_pika
from sqlalchemy import update

from app.database import SessionLocal
from app.models import Report, ReportStatus
from app.messaging.connection import get_channel, close_connection
from app.messaging.report_publisher import (
    REPORTS_EXCHANGE,
    REPORTS_QUEUE,
    REPORT_ROUTING_KEY,
)
from app.reports.generator import generate_click_report
from app.core.storage import upload_bytes


async def process_report(message):
    """Atomically claim a queued report, build tenant CSV data, and upload it.

    A conditional status update prevents two consumers from generating the same
    report concurrently. Success stores the MinIO object path and seven-day
    expiry; failures are handled by the outer consumer retry loop.
    """
    event = json.loads(message.body.decode())
    report_id = event["report_id"]
    tenant_id = event["tenant_id"]

    db = SessionLocal()

    try:
        # Atomically claim the report.
        result = db.execute(
            update(Report)
            .where(
                Report.id == report_id,
                Report.tenant_id == tenant_id,
                Report.status == ReportStatus.queued,
            )
            .values(
                status=ReportStatus.running,
                attempt_count=Report.attempt_count + 1,
            )
        )

        db.commit()

        # Another worker already claimed or completed this report.
        if result.rowcount == 0:
            print(f"Report {report_id} already claimed or completed.")
            return

        report = db.query(Report).filter(
            Report.id == report_id,
            Report.tenant_id == tenant_id,
        ).first()

        if not report:
            raise RuntimeError(f"Report {report_id} not found.")

        csv_data = generate_click_report(db, tenant_id)

        object_name = f"reports/{tenant_id}/{report_id}.csv"

        upload_bytes(object_name, csv_data, "text/csv")

        report.status = ReportStatus.ready
        report.file_path = object_name
        report.completed_at = datetime.now(timezone.utc)
        report.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        report.error_message = None

        db.commit()

        print(f"Report {report_id} generated successfully.")

    finally:
        db.close()


async def main():
    """Declare the report build queue and run its retry-aware consumer loop."""
    channel = await get_channel()
    await channel.set_qos(prefetch_count=1)

    exchange = await channel.declare_exchange(
        REPORTS_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )

    queue = await channel.declare_queue(
        REPORTS_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "snip.dead",
            "x-dead-letter-routing-key": "reports.build",
        },
    )

    await queue.bind(exchange, routing_key=REPORT_ROUTING_KEY)

    print("Report worker started...")

    async with queue.iterator() as queue_iter:
        async for message in queue_iter:
            headers = message.headers or {}
            attempt = int(headers.get("x-retry-count", 0))

            try:
                await process_report(message)
                await message.ack()

            except Exception as exc:
                print(
                    f"Report processing failed. "
                    f"Attempt {attempt + 1}/3: {exc}"
                )

                event = json.loads(message.body.decode())
                report_id = event["report_id"]
                tenant_id = event["tenant_id"]

                db = SessionLocal()

                try:
                    report = db.query(Report).filter(
                        Report.id == report_id,
                        Report.tenant_id == tenant_id,
                    ).first()

                    if report:
                        if attempt + 1 >= 3:
                            report.status = ReportStatus.failed
                            report.error_message = str(exc)[:2000]
                        else:
                            report.status = ReportStatus.queued

                        db.commit()

                finally:
                    db.close()

                if attempt + 1 >= 3:
                    await message.reject(requeue=False)

                else:
                    retry_message = aio_pika.Message(
                        body=message.body,
                        headers={
                            **headers,
                            "x-retry-count": attempt + 1,
                        },
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                        content_type="application/json",
                    )

                    await exchange.publish(
                        retry_message,
                        routing_key=REPORT_ROUTING_KEY,
                    )

                    await message.ack()


async def run():
    """Own report-worker startup and guarantee AMQP cleanup on shutdown."""
    try:
        await main()
    finally:
        await close_connection()


if __name__ == "__main__":
    asyncio.run(run())
