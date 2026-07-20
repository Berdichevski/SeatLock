import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.metrics import RESERVATIONS
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    Reservation,
    ReservationItem,
    ReservationStatus,
    Seat,
)
from app.schemas.commerce import ReservationCreate, ReservationItemRead, ReservationRead
from app.services.utils import add_audit_log, as_utc, atomic, utcnow


async def create_reservation(
    session: AsyncSession, user_id: uuid.UUID, request: ReservationCreate
) -> Reservation:
    if len(request.seat_ids) > settings.max_seats_per_reservation:
        raise AppError(
            "VALIDATION_ERROR",
            f"A reservation may contain at most {settings.max_seats_per_reservation} seats",
            status_code=422,
        )
    seat_ids = sorted(request.seat_ids)
    now = utcnow()
    async with atomic(session):
        event = await session.get(Event, request.event_id)
        if event is None:
            raise NotFoundError("EVENT_NOT_FOUND", "Event not found")
        if (
            event.status.value != "SALES_OPEN"
            or as_utc(event.sales_start_at) > now
            or as_utc(event.sales_end_at) <= now
        ):
            raise AppError("EVENT_SALES_CLOSED", "Sales are not open", status_code=409)

        result = await session.execute(
            select(EventSeat)
            .where(EventSeat.event_id == request.event_id, EventSeat.seat_id.in_(seat_ids))
            .order_by(EventSeat.id)
            .with_for_update()
        )
        event_seats = list(result.scalars())
        if len(event_seats) != len(seat_ids):
            found = {item.seat_id for item in event_seats}
            missing = sorted(set(seat_ids) - found)
            raise AppError(
                "VALIDATION_ERROR",
                "One or more seats do not belong to the event",
                status_code=422,
                details={"seat_ids": missing},
            )

        stale_reservations: set[uuid.UUID] = set()
        for event_seat in event_seats:
            if (
                event_seat.status is EventSeatStatus.HELD
                and event_seat.reserved_until is not None
                and as_utc(event_seat.reserved_until) <= now
            ):
                if event_seat.reservation_id:
                    stale_reservations.add(event_seat.reservation_id)
                event_seat.status = EventSeatStatus.AVAILABLE
                event_seat.reservation_id = None
                event_seat.reserved_until = None
                event_seat.version += 1
        for reservation_id in stale_reservations:
            stale = await session.get(Reservation, reservation_id)
            if stale and stale.status is ReservationStatus.ACTIVE:
                stale.status = ReservationStatus.EXPIRED

        unavailable = [
            item.seat_id for item in event_seats if item.status is not EventSeatStatus.AVAILABLE
        ]
        if unavailable:
            raise ConflictError(
                "SEAT_NOT_AVAILABLE",
                "One or more selected seats are not available",
                {"seat_ids": unavailable},
            )

        expires_at = now + timedelta(minutes=settings.reservation_ttl_minutes)
        reservation = Reservation(
            user_id=user_id,
            event_id=request.event_id,
            status=ReservationStatus.ACTIVE,
            expires_at=expires_at,
        )
        session.add(reservation)
        await session.flush()
        for event_seat in event_seats:
            event_seat.status = EventSeatStatus.HELD
            event_seat.reservation_id = reservation.id
            event_seat.reserved_until = expires_at
            event_seat.version += 1
            session.add(
                ReservationItem(
                    reservation_id=reservation.id,
                    event_seat_id=event_seat.id,
                    price=event_seat.price,
                )
            )
        add_audit_log(
            session,
            user_id=user_id,
            action="reservation.created",
            entity_type="reservation",
            entity_id=reservation.id,
            details={"event_id": request.event_id, "seat_ids": seat_ids},
        )
    RESERVATIONS.labels(result="created").inc()
    return reservation


async def cancel_reservation(
    session: AsyncSession, reservation_id: uuid.UUID, user_id: uuid.UUID, is_admin: bool = False
) -> Reservation:
    async with atomic(session):
        result = await session.execute(
            select(Reservation).where(Reservation.id == reservation_id).with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None:
            raise NotFoundError("RESERVATION_NOT_FOUND", "Reservation not found")
        if reservation.user_id != user_id and not is_admin:
            raise NotFoundError("RESERVATION_NOT_FOUND", "Reservation not found")
        if reservation.status is ReservationStatus.CANCELLED:
            return reservation
        if reservation.status is not ReservationStatus.ACTIVE:
            raise ConflictError("RESERVATION_NOT_ACTIVE", "Reservation is not active")
        seats_result = await session.execute(
            select(EventSeat)
            .where(EventSeat.reservation_id == reservation.id)
            .order_by(EventSeat.id)
            .with_for_update()
        )
        for event_seat in seats_result.scalars():
            event_seat.status = EventSeatStatus.AVAILABLE
            event_seat.reservation_id = None
            event_seat.reserved_until = None
            event_seat.version += 1
        reservation.status = ReservationStatus.CANCELLED
        add_audit_log(
            session,
            user_id=user_id,
            action="reservation.cancelled",
            entity_type="reservation",
            entity_id=reservation.id,
        )
    return reservation


async def reservation_to_schema(session: AsyncSession, reservation: Reservation) -> ReservationRead:
    result = await session.execute(
        select(ReservationItem, EventSeat, Seat)
        .join(EventSeat, EventSeat.id == ReservationItem.event_seat_id)
        .join(Seat, Seat.id == EventSeat.seat_id)
        .where(ReservationItem.reservation_id == reservation.id)
        .order_by(EventSeat.id)
    )
    items = [
        ReservationItemRead(
            event_seat_id=event_seat.id,
            seat_id=seat.id,
            section=seat.section,
            row=seat.row,
            number=seat.number,
            price=item.price,
        )
        for item, event_seat, seat in result.all()
    ]
    return ReservationRead(
        id=reservation.id,
        user_id=reservation.user_id,
        event_id=reservation.event_id,
        status=reservation.status,
        expires_at=reservation.expires_at,
        created_at=reservation.created_at,
        items=items,
        total_amount=sum((item.price for item in items), Decimal("0")),
    )
