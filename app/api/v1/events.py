from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.algorithms.adjacent_seats import CandidateSeat, find_best_adjacent_seats
from app.api.dependencies import require_roles
from app.core.exceptions import AccessDeniedError, ConflictError, NotFoundError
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
from app.db.session import get_session
from app.schemas.resources import (
    EventCreate,
    EventRead,
    EventSeatPublic,
    EventUpdate,
    PriceAssignment,
    SeatSearchRequest,
    SeatSearchResponse,
)
from app.services.utils import add_audit_log

router = APIRouter(tags=["events"])
organizer_dependency = require_roles(UserRole.ORGANIZER, UserRole.ADMIN)


async def _event_or_404(session: AsyncSession, event_id: int) -> Event:
    event = await session.get(Event, event_id)
    if event is None:
        raise NotFoundError("EVENT_NOT_FOUND", "Event not found")
    return event


def _ensure_owner(event: Event, user: User) -> None:
    if user.role is not UserRole.ADMIN and event.organizer_id != user.id:
        raise AccessDeniedError("Organizer can only manage their own events")


def _validate_event_dates(event: Event) -> None:
    if event.ends_at <= event.starts_at:
        raise ConflictError("INVALID_EVENT_DATES", "ends_at must be after starts_at")
    if event.sales_end_at <= event.sales_start_at or event.sales_end_at > event.starts_at:
        raise ConflictError("INVALID_EVENT_DATES", "Invalid sales period")


def _public_seat(event_seat: EventSeat, seat: Seat) -> EventSeatPublic:
    return EventSeatPublic(
        id=event_seat.id,
        seat_id=seat.id,
        section=seat.section,
        row=seat.row,
        number=seat.number,
        seat_type=seat.seat_type,
        coordinates=seat.coordinates,
        price=event_seat.price,
        status=("AVAILABLE" if event_seat.status is EventSeatStatus.AVAILABLE else "UNAVAILABLE"),
    )


@router.get("/events", response_model=list[EventRead])
async def list_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: str = Query(default="starts_at", pattern="^-?(starts_at|created_at|title)$"),
    category: str | None = None,
    city: str | None = None,
    venue_id: int | None = None,
    starts_from: date | None = None,
    starts_to: date | None = None,
    max_price: Decimal | None = Query(default=None, ge=0),
    has_available_seats: bool | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[Event]:
    query = (
        select(Event)
        .join(Hall, Hall.id == Event.hall_id)
        .join(Venue, Venue.id == Hall.venue_id)
        .where(
            Event.status.in_(
                [EventStatus.PUBLISHED, EventStatus.SALES_OPEN, EventStatus.SALES_CLOSED]
            )
        )
    )
    if category:
        query = query.where(Event.category == category)
    if city:
        query = query.where(Venue.city == city)
    if venue_id:
        query = query.where(Venue.id == venue_id)
    if starts_from:
        query = query.where(func.date(Event.starts_at) >= starts_from)
    if starts_to:
        query = query.where(func.date(Event.starts_at) <= starts_to)
    if max_price is not None:
        query = query.where(
            select(EventSeat.id)
            .where(EventSeat.event_id == Event.id, EventSeat.price <= max_price)
            .exists()
        )
    if has_available_seats:
        query = query.where(
            select(EventSeat.id)
            .where(
                EventSeat.event_id == Event.id,
                EventSeat.status == EventSeatStatus.AVAILABLE,
            )
            .exists()
        )
    sort_column = getattr(Event, sort.removeprefix("-"))
    query = query.order_by(sort_column.desc() if sort.startswith("-") else sort_column.asc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    return list((await session.execute(query)).scalars())


@router.post("/events", response_model=EventRead, status_code=status.HTTP_201_CREATED)
async def create_event(
    request: EventCreate,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    hall = await session.get(Hall, request.hall_id)
    if hall is None:
        raise NotFoundError("HALL_NOT_FOUND", "Hall not found")
    data = request.model_dump(exclude={"base_price"})
    event = Event(organizer_id=user.id, status=EventStatus.DRAFT, **data)
    session.add(event)
    await session.flush()
    seats_result = await session.execute(
        select(Seat.id).where(Seat.hall_id == hall.id, Seat.is_active).order_by(Seat.id)
    )
    seat_ids = list(seats_result.scalars())
    if not seat_ids:
        await session.rollback()
        raise ConflictError("HALL_HAS_NO_SEATS", "Cannot create an event in an empty hall")
    await session.execute(
        insert(EventSeat),
        [
            {
                "event_id": event.id,
                "seat_id": seat_id,
                "price": request.base_price,
                "status": EventSeatStatus.AVAILABLE,
                "version": 1,
            }
            for seat_id in seat_ids
        ],
    )
    add_audit_log(
        session,
        user_id=user.id,
        action="event.created",
        entity_type="event",
        entity_id=event.id,
        details={"hall_id": hall.id, "seat_count": len(seat_ids)},
    )
    await session.commit()
    await session.refresh(event)
    return event


@router.get("/events/{event_id}", response_model=EventRead)
async def get_event(event_id: int, session: AsyncSession = Depends(get_session)) -> Event:
    event = await _event_or_404(session, event_id)
    if event.status in {EventStatus.DRAFT, EventStatus.CANCELLED}:
        raise NotFoundError("EVENT_NOT_FOUND", "Event not found")
    return event


@router.patch("/events/{event_id}", response_model=EventRead)
async def update_event(
    event_id: int,
    request: EventUpdate,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    event = await _event_or_404(session, event_id)
    _ensure_owner(event, user)
    if event.status is not EventStatus.DRAFT:
        raise ConflictError("EVENT_NOT_EDITABLE", "Only draft events can be edited")
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(event, field, value)
    _validate_event_dates(event)
    await session.commit()
    await session.refresh(event)
    return event


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> None:
    event = await _event_or_404(session, event_id)
    _ensure_owner(event, user)
    if event.status is not EventStatus.DRAFT:
        raise ConflictError("EVENT_NOT_DELETABLE", "Only draft events can be deleted")
    await session.delete(event)
    await session.commit()


async def _transition(
    session: AsyncSession,
    event_id: int,
    user: User,
    allowed: set[EventStatus],
    target: EventStatus,
) -> Event:
    event = await _event_or_404(session, event_id)
    _ensure_owner(event, user)
    if event.status not in allowed:
        raise ConflictError(
            "INVALID_EVENT_STATUS",
            f"Cannot change event from {event.status.value} to {target.value}",
        )
    if target is EventStatus.PUBLISHED:
        count_result = await session.execute(
            select(func.count()).select_from(EventSeat).where(EventSeat.event_id == event.id)
        )
        if count_result.scalar_one() == 0:
            raise ConflictError("EVENT_HAS_NO_SEATS", "Event has no seats")
    event.status = target
    add_audit_log(
        session,
        user_id=user.id,
        action=f"event.{target.value.lower()}",
        entity_type="event",
        entity_id=event.id,
    )
    await session.commit()
    await session.refresh(event)
    return event


@router.post("/events/{event_id}/publish", response_model=EventRead)
async def publish_event(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    return await _transition(session, event_id, user, {EventStatus.DRAFT}, EventStatus.PUBLISHED)


@router.post("/events/{event_id}/open-sales", response_model=EventRead)
async def open_sales(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    return await _transition(
        session,
        event_id,
        user,
        {EventStatus.PUBLISHED, EventStatus.SALES_CLOSED},
        EventStatus.SALES_OPEN,
    )


@router.post("/events/{event_id}/close-sales", response_model=EventRead)
async def close_sales(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    return await _transition(
        session, event_id, user, {EventStatus.SALES_OPEN}, EventStatus.SALES_CLOSED
    )


@router.post("/events/{event_id}/cancel", response_model=EventRead)
async def cancel_event(
    event_id: int,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> Event:
    return await _transition(
        session,
        event_id,
        user,
        {
            EventStatus.DRAFT,
            EventStatus.PUBLISHED,
            EventStatus.SALES_OPEN,
            EventStatus.SALES_CLOSED,
        },
        EventStatus.CANCELLED,
    )


@router.get("/events/{event_id}/seats", response_model=list[EventSeatPublic])
async def list_event_seats(
    event_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=1000),
    section: str | None = None,
    available_only: bool = False,
    session: AsyncSession = Depends(get_session),
) -> list[EventSeatPublic]:
    event = await _event_or_404(session, event_id)
    if event.status is EventStatus.DRAFT:
        raise NotFoundError("EVENT_NOT_FOUND", "Event not found")
    query = (
        select(EventSeat, Seat)
        .join(Seat, Seat.id == EventSeat.seat_id)
        .where(EventSeat.event_id == event_id)
        .order_by(Seat.section, Seat.row, Seat.number)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if section:
        query = query.where(Seat.section == section)
    if available_only:
        query = query.where(EventSeat.status == EventSeatStatus.AVAILABLE)
    result = await session.execute(query)
    return [_public_seat(event_seat, seat) for event_seat, seat in result.all()]


@router.get("/events/{event_id}/seats/{event_seat_id}", response_model=EventSeatPublic)
async def get_event_seat(
    event_id: int, event_seat_id: int, session: AsyncSession = Depends(get_session)
) -> EventSeatPublic:
    result = await session.execute(
        select(EventSeat, Seat)
        .join(Seat, Seat.id == EventSeat.seat_id)
        .where(EventSeat.event_id == event_id, EventSeat.id == event_seat_id)
    )
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("SEAT_NOT_FOUND", "Event seat not found")
    return _public_seat(*row)


@router.post("/events/{event_id}/seats/prices", response_model=list[EventSeatPublic])
async def assign_prices(
    event_id: int,
    request: PriceAssignment,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[EventSeatPublic]:
    event = await _event_or_404(session, event_id)
    _ensure_owner(event, user)
    prices = {item.seat_id: item.price for item in request.prices}
    result = await session.execute(
        select(EventSeat)
        .where(EventSeat.event_id == event_id, EventSeat.seat_id.in_(sorted(prices)))
        .order_by(EventSeat.id)
        .with_for_update()
    )
    event_seats = list(result.scalars())
    if len(event_seats) != len(prices):
        raise NotFoundError("SEAT_NOT_FOUND", "One or more event seats were not found")
    blocked = [item.seat_id for item in event_seats if item.status is not EventSeatStatus.AVAILABLE]
    if blocked:
        raise ConflictError(
            "SEAT_NOT_EDITABLE", "Held or sold seat prices cannot be changed", {"seat_ids": blocked}
        )
    for item in event_seats:
        item.price = prices[item.seat_id]
    add_audit_log(
        session,
        user_id=user.id,
        action="event.prices_updated",
        entity_type="event",
        entity_id=event.id,
        details={"seat_ids": sorted(prices)},
    )
    await session.commit()
    rows_result = await session.execute(
        select(EventSeat, Seat)
        .join(Seat, Seat.id == EventSeat.seat_id)
        .where(EventSeat.id.in_([item.id for item in event_seats]))
        .order_by(EventSeat.id)
    )
    return [_public_seat(event_seat, seat) for event_seat, seat in rows_result.all()]


@router.post("/events/{event_id}/seats/search", response_model=SeatSearchResponse)
async def search_event_seats(
    event_id: int,
    request: SeatSearchRequest,
    session: AsyncSession = Depends(get_session),
) -> SeatSearchResponse:
    await _event_or_404(session, event_id)
    query = (
        select(EventSeat, Seat)
        .join(Seat, Seat.id == EventSeat.seat_id)
        .where(
            EventSeat.event_id == event_id,
            EventSeat.status == EventSeatStatus.AVAILABLE,
        )
    )
    preferences = request.preferences
    if preferences.section:
        query = query.where(Seat.section == preferences.section)
    if preferences.row:
        query = query.where(Seat.row == preferences.row)
    if preferences.seat_type:
        query = query.where(Seat.seat_type == preferences.seat_type)
    if preferences.maximum_price_per_seat is not None:
        query = query.where(EventSeat.price <= preferences.maximum_price_per_seat)
    rows = list((await session.execute(query)).all())
    candidates = [
        CandidateSeat(
            id=event_seat.id,
            section=seat.section,
            row=seat.row,
            number=seat.number,
            price=event_seat.price,
            seat_type=seat.seat_type,
        )
        for event_seat, seat in rows
    ]
    if preferences.adjacent:
        best = find_best_adjacent_seats(
            candidates, request.count, closer_to_center=preferences.closer_to_center
        )
    else:
        selected = sorted(candidates, key=lambda item: (item.price, item.section, item.row))[
            : request.count
        ]
        best = (
            (selected, float(sum((item.price for item in selected), Decimal("0"))))
            if len(selected) == request.count
            else None
        )
    if best is None:
        raise NotFoundError("ADJACENT_SEATS_NOT_FOUND", "No suitable seats were found")
    selected_ids = {item.id for item in best[0]}
    public = [
        _public_seat(event_seat, seat) for event_seat, seat in rows if event_seat.id in selected_ids
    ]
    return SeatSearchResponse(
        seats=public,
        total_amount=sum((item.price for item in best[0]), Decimal("0")),
        score=best[1],
    )
