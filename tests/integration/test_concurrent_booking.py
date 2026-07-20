import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.exceptions import ConflictError
from app.db.base import Base
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    EventStatus,
    Hall,
    Seat,
    User,
    UserRole,
    Venue,
)
from app.schemas.commerce import ReservationCreate
from app.services.reservation_service import create_reservation


@pytest.mark.integration
@pytest.mark.concurrency
async def test_twenty_users_cannot_hold_one_seat() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    engine = create_async_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    now = datetime.now(UTC)
    async with factory() as session:
        users = [
            User(
                email=f"race-{index}@example.com",
                password_hash="unused",
                first_name="Race",
                last_name=str(index),
                role=UserRole.USER,
            )
            for index in range(20)
        ]
        organizer = User(
            email="race-organizer@example.com",
            password_hash="unused",
            first_name="Race",
            last_name="Organizer",
            role=UserRole.ORGANIZER,
        )
        venue = Venue(name="Race venue", address="A", city="C", timezone="UTC")
        session.add_all([*users, organizer, venue])
        await session.flush()
        hall = Hall(venue_id=venue.id, name="Race hall", capacity=1)
        session.add(hall)
        await session.flush()
        seat = Seat(hall_id=hall.id, section="A", row="1", number="1")
        session.add(seat)
        await session.flush()
        event = Event(
            organizer_id=organizer.id,
            hall_id=hall.id,
            title="Race",
            category="test",
            starts_at=now + timedelta(days=2),
            ends_at=now + timedelta(days=2, hours=1),
            sales_start_at=now - timedelta(minutes=1),
            sales_end_at=now + timedelta(days=1),
            status=EventStatus.SALES_OPEN,
        )
        session.add(event)
        await session.flush()
        session.add(
            EventSeat(
                event_id=event.id,
                seat_id=seat.id,
                price=Decimal("100"),
                status=EventSeatStatus.AVAILABLE,
            )
        )
        await session.commit()
        user_ids = [user.id for user in users]
        event_id = event.id
        seat_id = seat.id

    async def attempt(user_id):  # type: ignore[no-untyped-def]
        async with factory() as session:
            try:
                return await create_reservation(
                    session,
                    user_id,
                    ReservationCreate(event_id=event_id, seat_ids=[seat_id]),
                )
            except ConflictError:
                return None

    results = await asyncio.gather(*(attempt(user_id) for user_id in user_ids))
    assert len([item for item in results if item is not None]) == 1
    await engine.dispose()
