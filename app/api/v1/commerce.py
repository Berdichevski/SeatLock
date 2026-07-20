import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.exceptions import NotFoundError
from app.db.models.entities import Order, Reservation, User, UserRole
from app.db.session import get_session
from app.schemas.commerce import (
    OrderCreate,
    OrderRead,
    PaymentRequest,
    ReservationCreate,
    ReservationRead,
)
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

router = APIRouter(tags=["reservations and orders"])


@router.post("/reservations", response_model=ReservationRead, status_code=status.HTTP_201_CREATED)
async def reserve_seats(
    request: ReservationCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ReservationRead:
    reservation = await create_reservation(session, user.id, request)
    return await reservation_to_schema(session, reservation)


@router.get("/reservations/{reservation_id}", response_model=ReservationRead)
async def get_reservation(
    reservation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ReservationRead:
    reservation = await session.get(Reservation, reservation_id)
    if reservation is None or (reservation.user_id != user.id and user.role is not UserRole.ADMIN):
        raise NotFoundError("RESERVATION_NOT_FOUND", "Reservation not found")
    return await reservation_to_schema(session, reservation)


@router.delete("/reservations/{reservation_id}", response_model=ReservationRead)
async def delete_reservation(
    reservation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ReservationRead:
    reservation = await cancel_reservation(
        session, reservation_id, user.id, user.role is UserRole.ADMIN
    )
    return await reservation_to_schema(session, reservation)


@router.get("/users/me/reservations", response_model=list[ReservationRead])
async def my_reservations(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ReservationRead]:
    result = await session.execute(
        select(Reservation)
        .where(Reservation.user_id == user.id)
        .order_by(Reservation.created_at.desc())
    )
    return [await reservation_to_schema(session, item) for item in result.scalars()]


@router.post("/orders", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def new_order(
    request: OrderCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderRead:
    order = await create_order(session, user.id, request, idempotency_key)
    return await order_to_schema(session, order)


@router.get("/orders/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderRead:
    order = await session.get(Order, order_id)
    if order is None or (order.user_id != user.id and user.role is not UserRole.ADMIN):
        raise NotFoundError("ORDER_NOT_FOUND", "Order not found")
    return await order_to_schema(session, order)


@router.get("/users/me/orders", response_model=list[OrderRead])
async def my_orders(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[OrderRead]:
    result = await session.execute(
        select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())
    )
    return [await order_to_schema(session, item) for item in result.scalars()]


@router.post("/orders/{order_id}/pay", response_model=OrderRead)
async def pay(
    order_id: uuid.UUID,
    request: PaymentRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderRead:
    order = await pay_order(session, order_id, user.id, request, idempotency_key)
    return await order_to_schema(session, order)


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
async def cancel(
    order_id: uuid.UUID,
    _: str = Header(alias="Idempotency-Key", min_length=8, max_length=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderRead:
    order = await cancel_order(session, order_id, user.id, user.role is UserRole.ADMIN)
    return await order_to_schema(session, order)
