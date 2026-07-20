from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_roles
from app.core.exceptions import AccessDeniedError, NotFoundError
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    Order,
    OrderStatus,
    Refund,
    RefundStatus,
    Reservation,
    ReservationStatus,
    User,
    UserRole,
)
from app.db.session import get_session
from app.schemas.commerce import EventAnalytics

router = APIRouter(tags=["analytics"])
organizer_dependency = require_roles(UserRole.ORGANIZER, UserRole.ADMIN)


async def _event_for_organizer(session: AsyncSession, event_id: int, user: User) -> Event:
    event = await session.get(Event, event_id)
    if event is None:
        raise NotFoundError("EVENT_NOT_FOUND", "Event not found")
    if user.role is not UserRole.ADMIN and event.organizer_id != user.id:
        raise AccessDeniedError("Organizer can only access analytics for their own events")
    return event


async def _analytics(session: AsyncSession, event: Event) -> EventAnalytics:
    seats_result = await session.execute(
        select(
            func.count(EventSeat.id),
            func.sum(case((EventSeat.status == EventSeatStatus.SOLD, 1), else_=0)),
            func.sum(case((EventSeat.status == EventSeatStatus.AVAILABLE, 1), else_=0)),
        ).where(EventSeat.event_id == event.id)
    )
    total, sold, available = seats_result.one()
    orders_result = await session.execute(
        select(func.coalesce(func.sum(Order.total_amount), 0), func.count(Order.id)).where(
            Order.event_id == event.id, Order.status == OrderStatus.PAID
        )
    )
    revenue, paid_orders = orders_result.one()
    reservations_result = await session.execute(
        select(
            func.count(Reservation.id),
            func.sum(case((Reservation.status == ReservationStatus.ACTIVE, 1), else_=0)),
        ).where(Reservation.event_id == event.id)
    )
    reservation_count, active_reservations = reservations_result.one()
    refunds_result = await session.execute(
        select(func.count(Refund.id))
        .join(Order, Order.id == Refund.order_id)
        .where(
            Order.event_id == event.id,
            Refund.status == RefundStatus.COMPLETED,
        )
    )
    refunds = refunds_result.scalar_one()
    total = int(total or 0)
    sold = int(sold or 0)
    revenue = Decimal(revenue or 0)
    return EventAnalytics(
        event_id=event.id,
        total_seats=total,
        sold_tickets=sold,
        available_seats=int(available or 0),
        occupancy_percent=round(sold / total * 100, 2) if total else 0,
        revenue=revenue,
        average_ticket_price=(revenue / sold).quantize(Decimal("0.01")) if sold else Decimal("0"),
        active_reservations=int(active_reservations or 0),
        refunds=int(refunds or 0),
        conversion_percent=(
            round(int(paid_orders or 0) / int(reservation_count or 0) * 100, 2)
            if reservation_count
            else 0
        ),
    )


@router.get("/organizer/events/{event_id}/analytics", response_model=EventAnalytics)
@router.get("/organizer/events/{event_id}/sales", response_model=EventAnalytics)
@router.get("/organizer/events/{event_id}/occupancy", response_model=EventAnalytics)
async def event_analytics(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> EventAnalytics:
    event = await _event_for_organizer(session, event_id, user)
    return await _analytics(session, event)


@router.get("/organizer/reports", response_model=list[EventAnalytics])
async def organizer_reports(
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[EventAnalytics]:
    query = select(Event).order_by(Event.starts_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(Event.organizer_id == user.id)
    events = list((await session.execute(query)).scalars())
    return [await _analytics(session, event) for event in events]
