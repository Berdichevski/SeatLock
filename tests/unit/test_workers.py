from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    EventStatus,
    Hall,
    Reservation,
    ReservationStatus,
    Seat,
    User,
    UserRole,
    Venue,
)
from app.workers.expired_reservations import release_expired_reservations
from app.workers.scheduled_events import update_scheduled_events


async def test_workers_release_expired_reservation_and_complete_event(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        user = User(
            email="worker@example.com",
            password_hash="unused",
            first_name="Worker",
            last_name="Test",
            role=UserRole.USER,
        )
        venue = Venue(name="V", address="A", city="C", timezone="UTC")
        session.add_all([user, venue])
        await session.flush()
        hall = Hall(venue_id=venue.id, name="H", capacity=1)
        session.add(hall)
        await session.flush()
        seat = Seat(hall_id=hall.id, section="A", row="1", number="1")
        session.add(seat)
        await session.flush()
        event = Event(
            organizer_id=user.id,
            hall_id=hall.id,
            title="Old event",
            category="test",
            starts_at=now - timedelta(hours=2),
            ends_at=now - timedelta(hours=1),
            sales_start_at=now - timedelta(days=2),
            sales_end_at=now - timedelta(hours=3),
            status=EventStatus.SALES_OPEN,
        )
        session.add(event)
        await session.flush()
        reservation = Reservation(
            user_id=user.id,
            event_id=event.id,
            status=ReservationStatus.ACTIVE,
            expires_at=now - timedelta(minutes=1),
        )
        session.add(reservation)
        await session.flush()
        event_seat = EventSeat(
            event_id=event.id,
            seat_id=seat.id,
            price=Decimal("100"),
            status=EventSeatStatus.HELD,
            reservation_id=reservation.id,
            reserved_until=reservation.expires_at,
        )
        session.add(event_seat)
        await session.commit()

    async with session_factory() as session:
        assert await release_expired_reservations(session) == 1
    async with session_factory() as session:
        stored_reservation = await session.get(Reservation, reservation.id)
        stored_seat = await session.get(EventSeat, event_seat.id)
        assert stored_reservation and stored_reservation.status is ReservationStatus.EXPIRED
        assert stored_seat and stored_seat.status is EventSeatStatus.AVAILABLE
        assert stored_seat.reservation_id is None

    async with session_factory() as session:
        assert await update_scheduled_events(session) >= 1
    async with session_factory() as session:
        status = await session.scalar(select(Event.status).where(Event.id == event.id))
        assert status is EventStatus.COMPLETED
