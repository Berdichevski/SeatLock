import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    EventStatus,
    Hall,
    OrderStatus,
    Reservation,
    ReservationItem,
    ReservationStatus,
    Seat,
    User,
    UserRole,
    Venue,
)
from app.schemas.commerce import OrderCreate, PaymentRequest, ReservationCreate
from app.services.order_service import (
    cancel_order,
    create_order,
    order_to_schema,
    pay_order,
)
from app.services.reservation_service import (
    cancel_reservation,
    create_reservation,
    reservation_to_schema,
)


async def seed_sale(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[uuid.UUID, uuid.UUID, int, list[int]]:
    now = datetime.now(UTC)
    async with factory() as session:
        user = User(
            email="service-user@example.com",
            password_hash="unused",
            first_name="Service",
            last_name="User",
            role=UserRole.USER,
        )
        other = User(
            email="service-other@example.com",
            password_hash="unused",
            first_name="Other",
            last_name="User",
            role=UserRole.USER,
        )
        organizer = User(
            email="service-organizer@example.com",
            password_hash="unused",
            first_name="Organizer",
            last_name="User",
            role=UserRole.ORGANIZER,
        )
        venue = Venue(name="Service venue", address="A", city="C", timezone="UTC")
        session.add_all([user, other, organizer, venue])
        await session.flush()
        hall = Hall(venue_id=venue.id, name="Service hall", capacity=4)
        session.add(hall)
        await session.flush()
        seats = [
            Seat(hall_id=hall.id, section="A", row="1", number=str(number))
            for number in range(1, 5)
        ]
        session.add_all(seats)
        await session.flush()
        event = Event(
            organizer_id=organizer.id,
            hall_id=hall.id,
            title="Service event",
            category="test",
            starts_at=now + timedelta(days=2),
            ends_at=now + timedelta(days=2, hours=1),
            sales_start_at=now - timedelta(minutes=1),
            sales_end_at=now + timedelta(days=1),
            status=EventStatus.SALES_OPEN,
        )
        session.add(event)
        await session.flush()
        session.add_all(
            [
                EventSeat(
                    event_id=event.id,
                    seat_id=seat.id,
                    price=Decimal("100"),
                    status=EventSeatStatus.AVAILABLE,
                )
                for seat in seats
            ]
        )
        await session.commit()
        return user.id, other.id, event.id, [seat.id for seat in seats]


async def test_services_cover_success_idempotency_failure_and_cancellation(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, other_id, event_id, seat_ids = await seed_sale(session_factory)
    async with session_factory() as session:
        reservation = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[0]])
        )
        schema = await reservation_to_schema(session, reservation)
        assert schema.total_amount == Decimal("100")
        assert schema.items[0].seat_id == seat_ids[0]

    async with session_factory() as session:
        with pytest.raises(ConflictError, match="not available"):
            await create_reservation(
                session,
                other_id,
                ReservationCreate(event_id=event_id, seat_ids=[seat_ids[0]]),
            )

    order_request = OrderCreate(reservation_id=reservation.id)
    async with session_factory() as session:
        order = await create_order(session, user_id, order_request, "service-order-key")
        order_id = order.id
        repeated = await create_order(session, user_id, order_request, "service-order-key")
        assert repeated.id == order_id
        with pytest.raises(ConflictError, match="another request"):
            await create_order(
                session,
                user_id,
                OrderCreate(reservation_id=reservation.id, currency="USD"),
                "service-order-key",
            )

    async with session_factory() as session:
        paid = await pay_order(
            session,
            order_id,
            user_id,
            PaymentRequest(outcome="success"),
            "service-payment-key",
        )
        assert paid.status is OrderStatus.PAID
        repeated = await pay_order(
            session,
            order_id,
            user_id,
            PaymentRequest(outcome="success"),
            "service-payment-key",
        )
        assert repeated.id == order_id
        paid_schema = await order_to_schema(session, paid)
        assert len(paid_schema.tickets) == 1
        with pytest.raises(ConflictError, match="already paid"):
            await pay_order(
                session,
                order_id,
                user_id,
                PaymentRequest(outcome="success"),
                "another-payment-key",
            )
        with pytest.raises(ConflictError, match="refund flow"):
            await cancel_order(session, order_id, user_id)

    async with session_factory() as session:
        cancelled_reservation = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[1]])
        )
    async with session_factory() as session:
        cancelled_reservation = await cancel_reservation(session, cancelled_reservation.id, user_id)
        assert cancelled_reservation.status is ReservationStatus.CANCELLED
        again = await cancel_reservation(session, cancelled_reservation.id, user_id)
        assert again.status is ReservationStatus.CANCELLED

    async with session_factory() as session:
        failed_reservation = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[2]])
        )
    async with session_factory() as session:
        failed_order = await create_order(
            session,
            user_id,
            OrderCreate(reservation_id=failed_reservation.id),
            "failed-service-order",
        )
    async with session_factory() as session:
        failed_order = await pay_order(
            session,
            failed_order.id,
            user_id,
            PaymentRequest(outcome="failure"),
            "failed-service-payment",
        )
        assert failed_order.status is OrderStatus.PAYMENT_FAILED
    async with session_factory() as session:
        cancelled_order = await cancel_order(session, failed_order.id, user_id)
        cancelled_order_id = cancelled_order.id
        assert cancelled_order.status is OrderStatus.CANCELLED
        again = await cancel_order(session, failed_order.id, user_id)
        assert again.status is OrderStatus.CANCELLED
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="cannot be paid"):
            await pay_order(
                session,
                cancelled_order_id,
                user_id,
                PaymentRequest(outcome="success"),
                "cancelled-order-payment",
            )

    async with session_factory() as session:
        expiring = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[1]])
        )
    async with session_factory() as session:
        expiring_order = await create_order(
            session,
            user_id,
            OrderCreate(reservation_id=expiring.id),
            "expiring-service-order",
        )
        expiring_order_id = expiring_order.id
    async with session_factory() as session:
        stored = await session.get(Reservation, expiring.id)
        assert stored
        stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="expired"):
            await pay_order(
                session,
                expiring_order_id,
                user_id,
                PaymentRequest(outcome="success"),
                "expiring-service-payment",
            )


async def test_reservation_service_rejects_invalid_requests_and_reclaims_stale_hold(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, other_id, event_id, seat_ids = await seed_sale(session_factory)
    async with session_factory() as session:
        with pytest.raises(AppError, match="at most"):
            await create_reservation(
                session,
                user_id,
                ReservationCreate(event_id=event_id, seat_ids=list(range(100, 111))),
            )
        with pytest.raises(NotFoundError):
            await create_reservation(
                session, user_id, ReservationCreate(event_id=9999, seat_ids=[1])
            )
        with pytest.raises(AppError, match="do not belong"):
            await create_reservation(
                session, user_id, ReservationCreate(event_id=event_id, seat_ids=[9999])
            )

    async with session_factory() as session:
        event = await session.get(Event, event_id)
        assert event
        event.status = EventStatus.SALES_CLOSED
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(AppError, match="not open"):
            await create_reservation(
                session,
                user_id,
                ReservationCreate(event_id=event_id, seat_ids=[seat_ids[3]]),
            )
    async with session_factory() as session:
        event = await session.get(Event, event_id)
        assert event
        event.status = EventStatus.SALES_OPEN
        stale = Reservation(
            user_id=other_id,
            event_id=event_id,
            status=ReservationStatus.ACTIVE,
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
        session.add(stale)
        await session.flush()
        await session.commit()

    async with session_factory() as session:
        from sqlalchemy import select

        held = await session.scalar(select(EventSeat).where(EventSeat.seat_id == seat_ids[3]))
        assert held
        held.status = EventSeatStatus.HELD
        held.reservation_id = stale.id
        held.reserved_until = stale.expires_at
        await session.commit()
    async with session_factory() as session:
        reclaimed = await create_reservation(
            session,
            user_id,
            ReservationCreate(event_id=event_id, seat_ids=[seat_ids[3]]),
        )
    assert reclaimed.status is ReservationStatus.ACTIVE


async def test_service_error_paths_and_ownership(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, other_id, event_id, seat_ids = await seed_sale(session_factory)
    async with session_factory() as session:
        first = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[0]])
        )
    async with session_factory() as session:
        first_order = await create_order(
            session, user_id, OrderCreate(reservation_id=first.id), "ownership-order-key"
        )
        first_order_id = first_order.id
        with pytest.raises(ConflictError, match="unavailable"):
            await create_order(
                session, other_id, OrderCreate(reservation_id=first.id), "ownership-order-key"
            )
    async with session_factory() as session:
        await pay_order(
            session,
            first_order_id,
            user_id,
            PaymentRequest(outcome="success"),
            "ownership-payment-key",
        )
    async with session_factory() as session:
        with pytest.raises(NotFoundError):
            await pay_order(
                session,
                first_order_id,
                other_id,
                PaymentRequest(outcome="success"),
                "ownership-payment-key",
            )
        with pytest.raises(ConflictError, match="not active"):
            await cancel_reservation(session, first.id, user_id)

    async with session_factory() as session:
        with pytest.raises(NotFoundError):
            await create_order(
                session, user_id, OrderCreate(reservation_id=uuid.uuid4()), "missing-res-key"
            )
        with pytest.raises(NotFoundError):
            await pay_order(
                session,
                uuid.uuid4(),
                user_id,
                PaymentRequest(outcome="success"),
                "missing-order-key",
            )
        with pytest.raises(NotFoundError):
            await cancel_order(session, uuid.uuid4(), user_id)
        with pytest.raises(NotFoundError):
            await cancel_reservation(session, uuid.uuid4(), user_id)

    async with session_factory() as session:
        cancelled = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[1]])
        )
    async with session_factory() as session:
        with pytest.raises(NotFoundError):
            await cancel_reservation(session, cancelled.id, other_id)
        await cancel_reservation(session, cancelled.id, user_id)
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="not active"):
            await create_order(
                session,
                user_id,
                OrderCreate(reservation_id=cancelled.id),
                "cancelled-res-order",
            )

    now = datetime.now(UTC)
    async with session_factory() as session:
        expired = Reservation(
            user_id=user_id,
            event_id=event_id,
            status=ReservationStatus.ACTIVE,
            expires_at=now - timedelta(seconds=1),
        )
        empty = Reservation(
            user_id=user_id,
            event_id=event_id,
            status=ReservationStatus.ACTIVE,
            expires_at=now + timedelta(minutes=5),
        )
        session.add_all([expired, empty])
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="expired"):
            await create_order(
                session,
                user_id,
                OrderCreate(reservation_id=expired.id),
                "expired-res-order",
            )
        with pytest.raises(ConflictError, match="no seats"):
            await create_order(
                session, user_id, OrderCreate(reservation_id=empty.id), "empty-res-order"
            )

    async with session_factory() as session:
        altered = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[2]])
        )
    async with session_factory() as session:
        altered_order = await create_order(
            session,
            user_id,
            OrderCreate(reservation_id=altered.id),
            "altered-order-key",
        )
        altered_order_id = altered_order.id
    async with session_factory() as session:
        stored = await session.get(Reservation, altered.id)
        assert stored
        stored.status = ReservationStatus.CANCELLED
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="not active"):
            await pay_order(
                session,
                altered_order_id,
                user_id,
                PaymentRequest(outcome="success"),
                "altered-payment-key",
            )

    async with session_factory() as session:
        unavailable = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[3]])
        )
    async with session_factory() as session:
        unavailable_order = await create_order(
            session,
            user_id,
            OrderCreate(reservation_id=unavailable.id),
            "unavailable-order-key",
        )
        unavailable_order_id = unavailable_order.id
    async with session_factory() as session:
        item = await session.scalar(
            select(ReservationItem).where(ReservationItem.reservation_id == unavailable.id)
        )
        assert item
        event_seat = await session.get(EventSeat, item.event_seat_id)
        assert event_seat
        event_seat.status = EventSeatStatus.AVAILABLE
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(ConflictError, match="no longer held"):
            await pay_order(
                session,
                unavailable_order_id,
                user_id,
                PaymentRequest(outcome="success"),
                "unavailable-payment-key",
            )
