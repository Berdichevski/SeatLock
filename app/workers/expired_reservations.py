from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import EXPIRED_RESERVATIONS_RELEASED
from app.db.models.entities import (
    EventSeat,
    EventSeatStatus,
    Reservation,
    ReservationStatus,
)
from app.services.utils import utcnow


async def release_expired_reservations(session: AsyncSession, *, batch_size: int = 100) -> int:
    now = utcnow()
    async with session.begin():
        result = await session.execute(
            select(Reservation)
            .where(
                Reservation.status == ReservationStatus.ACTIVE,
                Reservation.expires_at <= now,
            )
            .order_by(Reservation.expires_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        reservations = list(result.scalars())
        for reservation in reservations:
            seats_result = await session.execute(
                select(EventSeat)
                .where(EventSeat.reservation_id == reservation.id)
                .order_by(EventSeat.id)
                .with_for_update(skip_locked=True)
            )
            for event_seat in seats_result.scalars():
                if event_seat.status is EventSeatStatus.HELD:
                    event_seat.status = EventSeatStatus.AVAILABLE
                    event_seat.reservation_id = None
                    event_seat.reserved_until = None
                    event_seat.version += 1
            reservation.status = ReservationStatus.EXPIRED
    if reservations:
        EXPIRED_RESERVATIONS_RELEASED.inc(len(reservations))
    return len(reservations)
