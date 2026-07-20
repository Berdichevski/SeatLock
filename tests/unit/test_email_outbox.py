from datetime import timedelta
from email.message import EmailMessage

import aiosmtplib
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db.models.entities import EmailOutbox, EmailStatus
from app.services.email_service import enqueue_email, send_email
from app.services.utils import utcnow
from app.workers.email_outbox import process_email_outbox


async def test_email_outbox_delivers_and_retries(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        delivered = enqueue_email(
            session,
            recipient="Buyer@Example.com",
            subject="Your tickets",
            body_text="Ticket SL-123",
            template="purchase_confirmation",
        )
        failed = enqueue_email(
            session,
            recipient="retry@example.com",
            subject="Retry",
            body_text="Try again",
            template="refund_confirmation",
        )
        await session.commit()

    sent_to: list[str] = []

    async def mixed_sender(message: EmailOutbox) -> None:
        if message.id == failed.id:
            raise ConnectionError("SMTP unavailable")
        sent_to.append(message.recipient)

    assert (
        await process_email_outbox(
            session_factory, sender=mixed_sender, enabled=True, batch_size=10
        )
        == 2
    )
    assert sent_to == ["buyer@example.com"]

    async with session_factory() as session:
        stored_delivered = await session.get(EmailOutbox, delivered.id)
        stored_failed = await session.get(EmailOutbox, failed.id)
        assert stored_delivered and stored_delivered.status is EmailStatus.SENT
        assert stored_delivered.sent_at is not None
        assert stored_failed and stored_failed.status is EmailStatus.FAILED
        assert stored_failed.attempt_count == 1
        assert "ConnectionError" in (stored_failed.last_error or "")
        stored_failed.next_attempt_at = utcnow() - timedelta(seconds=1)
        await session.commit()

    retried: list[str] = []

    async def successful_sender(message: EmailOutbox) -> None:
        retried.append(message.recipient)

    assert (
        await process_email_outbox(session_factory, sender=successful_sender, enabled=True)
        == 1
    )
    assert retried == ["retry@example.com"]
    assert await process_email_outbox(session_factory, enabled=False) == 0


async def test_smtp_message_uses_configured_transport(monkeypatch: object) -> None:
    captured: dict[str, object] = {}

    async def fake_send(message: EmailMessage, **kwargs: object) -> None:
        captured["message"] = message
        captured.update(kwargs)

    monkeypatch.setattr(aiosmtplib, "send", fake_send)  # type: ignore[attr-defined]
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")  # type: ignore[attr-defined]
    monkeypatch.setattr(settings, "smtp_port", 2525)  # type: ignore[attr-defined]
    message = EmailOutbox(
        recipient="user@example.com",
        subject="SeatLock test",
        body_text="Test body",
        template="test",
    )

    await send_email(message)

    email = captured["message"]
    assert isinstance(email, EmailMessage)
    assert email["To"] == "user@example.com"
    assert email["Subject"] == "SeatLock test"
    assert captured["hostname"] == "smtp.test"
    assert captured["port"] == 2525
