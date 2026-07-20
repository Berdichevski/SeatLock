from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_roles
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.entities import Event, EventStatus, Hall, Seat, User, UserRole, Venue
from app.db.session import get_session
from app.schemas.resources import (
    HallCreate,
    HallRead,
    HallUpdate,
    SeatBulkCreate,
    SeatCreate,
    SeatRead,
    SeatUpdate,
    VenueCreate,
    VenueRead,
    VenueUpdate,
)

router = APIRouter(tags=["venues and halls"])
admin_dependency = require_roles(UserRole.ADMIN)


async def _commit_or_conflict(session: AsyncSession, message: str) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("RESOURCE_CONFLICT", message) from exc


async def _venue_or_404(session: AsyncSession, venue_id: int) -> Venue:
    venue = await session.get(Venue, venue_id)
    if venue is None:
        raise NotFoundError("VENUE_NOT_FOUND", "Venue not found")
    return venue


async def _hall_or_404(session: AsyncSession, hall_id: int) -> Hall:
    hall = await session.get(Hall, hall_id)
    if hall is None:
        raise NotFoundError("HALL_NOT_FOUND", "Hall not found")
    return hall


async def _seat_or_404(session: AsyncSession, seat_id: int) -> Seat:
    seat = await session.get(Seat, seat_id)
    if seat is None:
        raise NotFoundError("SEAT_NOT_FOUND", "Seat not found")
    return seat


async def _ensure_hall_editable(session: AsyncSession, hall_id: int) -> None:
    result = await session.execute(
        select(Event.id).where(
            Event.hall_id == hall_id,
            Event.status.in_(
                [EventStatus.PUBLISHED, EventStatus.SALES_OPEN, EventStatus.SALES_CLOSED]
            ),
        )
    )
    if result.first() is not None:
        raise ConflictError(
            "HALL_IN_USE", "Seats cannot be structurally changed after an event is published"
        )


@router.get("/venues", response_model=list[VenueRead])
async def list_venues(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    city: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[Venue]:
    query = select(Venue).order_by(Venue.name).offset((page - 1) * page_size).limit(page_size)
    if city:
        query = query.where(Venue.city == city)
    return list((await session.execute(query)).scalars())


@router.post("/venues", response_model=VenueRead, status_code=status.HTTP_201_CREATED)
async def create_venue(
    request: VenueCreate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Venue:
    venue = Venue(**request.model_dump())
    session.add(venue)
    await _commit_or_conflict(session, "Venue already exists")
    await session.refresh(venue)
    return venue


@router.get("/venues/{venue_id}", response_model=VenueRead)
async def get_venue(venue_id: int, session: AsyncSession = Depends(get_session)) -> Venue:
    return await _venue_or_404(session, venue_id)


@router.patch("/venues/{venue_id}", response_model=VenueRead)
async def update_venue(
    venue_id: int,
    request: VenueUpdate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Venue:
    venue = await _venue_or_404(session, venue_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(venue, field, value)
    await _commit_or_conflict(session, "Venue update conflicts with an existing resource")
    await session.refresh(venue)
    return venue


@router.delete("/venues/{venue_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_venue(
    venue_id: int,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> None:
    venue = await _venue_or_404(session, venue_id)
    await session.delete(venue)
    await _commit_or_conflict(session, "Venue is in use")


@router.get("/venues/{venue_id}/halls", response_model=list[HallRead])
async def list_halls(venue_id: int, session: AsyncSession = Depends(get_session)) -> list[Hall]:
    await _venue_or_404(session, venue_id)
    result = await session.execute(
        select(Hall).where(Hall.venue_id == venue_id).order_by(Hall.name)
    )
    return list(result.scalars())


@router.post(
    "/venues/{venue_id}/halls", response_model=HallRead, status_code=status.HTTP_201_CREATED
)
async def create_hall(
    venue_id: int,
    request: HallCreate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Hall:
    await _venue_or_404(session, venue_id)
    hall = Hall(venue_id=venue_id, capacity=0, **request.model_dump())
    session.add(hall)
    await _commit_or_conflict(session, "Hall name must be unique within a venue")
    await session.refresh(hall)
    return hall


@router.get("/halls/{hall_id}", response_model=HallRead)
async def get_hall(hall_id: int, session: AsyncSession = Depends(get_session)) -> Hall:
    return await _hall_or_404(session, hall_id)


@router.patch("/halls/{hall_id}", response_model=HallRead)
async def update_hall(
    hall_id: int,
    request: HallUpdate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Hall:
    hall = await _hall_or_404(session, hall_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(hall, field, value)
    await _commit_or_conflict(session, "Hall update conflicts with an existing resource")
    await session.refresh(hall)
    return hall


@router.delete("/halls/{hall_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_hall(
    hall_id: int,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> None:
    hall = await _hall_or_404(session, hall_id)
    await _ensure_hall_editable(session, hall.id)
    await session.delete(hall)
    await _commit_or_conflict(session, "Hall is in use")


@router.get("/halls/{hall_id}/seats", response_model=list[SeatRead])
async def list_seats(
    hall_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
) -> list[Seat]:
    await _hall_or_404(session, hall_id)
    result = await session.execute(
        select(Seat)
        .where(Seat.hall_id == hall_id)
        .order_by(Seat.section, Seat.row, Seat.number)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(result.scalars())


async def _refresh_capacity(session: AsyncSession, hall: Hall) -> None:
    result = await session.execute(
        select(func.count()).select_from(Seat).where(Seat.hall_id == hall.id, Seat.is_active)
    )
    hall.capacity = result.scalar_one()


@router.post("/halls/{hall_id}/seats", response_model=SeatRead, status_code=201)
async def create_seat(
    hall_id: int,
    request: SeatCreate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Seat:
    hall = await _hall_or_404(session, hall_id)
    await _ensure_hall_editable(session, hall_id)
    seat = Seat(hall_id=hall_id, **request.model_dump())
    session.add(seat)
    await session.flush()
    await _refresh_capacity(session, hall)
    await _commit_or_conflict(session, "Seat coordinates must be unique within a hall")
    await session.refresh(seat)
    return seat


@router.post("/halls/{hall_id}/seats/bulk", response_model=list[SeatRead], status_code=201)
async def create_seats_bulk(
    hall_id: int,
    request: SeatBulkCreate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[Seat]:
    hall = await _hall_or_404(session, hall_id)
    await _ensure_hall_editable(session, hall_id)
    seats = [Seat(hall_id=hall_id, **item.model_dump()) for item in request.seats]
    session.add_all(seats)
    await session.flush()
    await _refresh_capacity(session, hall)
    await _commit_or_conflict(session, "Duplicate seats in hall")
    return seats


@router.patch("/seats/{seat_id}", response_model=SeatRead)
async def update_seat(
    seat_id: int,
    request: SeatUpdate,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> Seat:
    seat = await _seat_or_404(session, seat_id)
    await _ensure_hall_editable(session, seat.hall_id)
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(seat, field, value)
    hall = await _hall_or_404(session, seat.hall_id)
    await _refresh_capacity(session, hall)
    await _commit_or_conflict(session, "Duplicate seat in hall")
    await session.refresh(seat)
    return seat


@router.delete("/seats/{seat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_seat(
    seat_id: int,
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> None:
    seat = await _seat_or_404(session, seat_id)
    await _ensure_hall_editable(session, seat.hall_id)
    hall = await _hall_or_404(session, seat.hall_id)
    await session.execute(delete(Seat).where(Seat.id == seat.id))
    await session.flush()
    await _refresh_capacity(session, hall)
    await _commit_or_conflict(session, "Seat is in use")
