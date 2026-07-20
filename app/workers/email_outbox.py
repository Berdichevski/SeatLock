import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.metrics import EMAIL_OUTBOX_PENDING, EMAILS
from app.db.models.entities import EmailOutbox, EmailStatus
from app.services.email_service import send_email
from app.services.utils import utcnow

logger = logging.getLogger("seatlock.email")
EmailSender = Callable[[EmailOutbox], Awaitable[None]]


async def _update_pending_gauge(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        result = await session.execute(
            select(func.count(EmailOutbox.id)).where(
                EmailOutbox.status.in_((EmailStatus.PENDING, EmailStatus.FAILED)),
                EmailOutbox.attempt_count < EmailOutbox.max_attempts,
            )
        )
        EMAIL_OUTBOX_PENDING.set(result.scalar_one())


async def process_email_outbox(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    sender: EmailSender = send_email,
    enabled: bool | None = None,
    batch_size: int | None = None,
) -> int:
    if enabled is None:
        enabled = settings.email_enabled
    if not enabled:
        await _update_pending_gauge(session_factory)
        return 0

    now = utcnow()
    stale_before = now - timedelta(minutes=5)
    async with session_factory() as session:
        result = await session.execute(
            select(EmailOutbox)
            .where(
                EmailOutbox.attempt_count < EmailOutbox.max_attempts,
                or_(
                    and_(
                        EmailOutbox.status.in_((EmailStatus.PENDING, EmailStatus.FAILED)),
                        EmailOutbox.next_attempt_at <= now,
                    ),
                    and_(
                        EmailOutbox.status == EmailStatus.PROCESSING,
                        EmailOutbox.locked_at <= stale_before,
                    ),
                ),
            )
            .order_by(EmailOutbox.created_at)
            .limit(batch_size or settings.email_batch_size)
            .with_for_update(skip_locked=True)
        )
        messages = list(result.scalars())
        for message in messages:
            message.status = EmailStatus.PROCESSING
            message.locked_at = now
            message.attempt_count += 1
        await session.commit()

    for claimed in messages:
        try:
            await sender(claimed)
        except Exception as exc:
            logger.warning(
                "email_delivery_failed message_id=%s template=%s attempt=%s",
                claimed.id,
                claimed.template,
                claimed.attempt_count,
            )
            async with session_factory() as session:
                stored = await session.get(EmailOutbox, claimed.id, with_for_update=True)
                if stored is not None:
                    stored.status = EmailStatus.FAILED
                    stored.locked_at = None
                    stored.last_error = f"{type(exc).__name__}: {exc}"[:1000]
                    delay = settings.email_retry_base_seconds * 2 ** (stored.attempt_count - 1)
                    stored.next_attempt_at = utcnow() + timedelta(seconds=delay)
                    await session.commit()
            EMAILS.labels(result="failed", template=claimed.template).inc()
        else:
            async with session_factory() as session:
                stored = await session.get(EmailOutbox, claimed.id, with_for_update=True)
                if stored is not None:
                    stored.status = EmailStatus.SENT
                    stored.sent_at = utcnow()
                    stored.locked_at = None
                    stored.last_error = None
                    await session.commit()
            EMAILS.labels(result="sent", template=claimed.template).inc()

    await _update_pending_gauge(session_factory)
    return len(messages)
