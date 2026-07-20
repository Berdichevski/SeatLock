from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import Event, EventStatus
from app.services.utils import utcnow


async def update_scheduled_events(session: AsyncSession) -> int:
    now = utcnow()
    async with session.begin():
        closed = await session.execute(
            update(Event)
            .where(Event.status == EventStatus.SALES_OPEN, Event.sales_end_at <= now)
            .values(status=EventStatus.SALES_CLOSED)
        )
        completed = await session.execute(
            update(Event)
            .where(
                Event.status.in_(
                    [EventStatus.PUBLISHED, EventStatus.SALES_OPEN, EventStatus.SALES_CLOSED]
                ),
                Event.ends_at <= now,
            )
            .values(status=EventStatus.COMPLETED)
        )
    return int(getattr(closed, "rowcount", 0) or 0) + int(getattr(completed, "rowcount", 0) or 0)
