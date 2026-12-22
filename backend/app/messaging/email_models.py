"""SQLAlchemy persistence record for email delivery state and retries."""

from datetime import datetime

from sqlalchemy import (
    BigInteger, String, Text, Integer, DateTime,
    TIMESTAMP, func, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class EmailJob(Base):
    """Durable email delivery state keyed by the event ID consumed by workers."""

    __tablename__ = "email_jobs"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )

    event_id: Mapped[str] = mapped_column(
        String(26), unique=True, nullable=False
    )

    recipient: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    subject: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    body: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), default="queued", nullable=False
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    last_error: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )