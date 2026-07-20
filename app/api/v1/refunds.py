import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.exceptions import AccessDeniedError, ConflictError, NotFoundError
from app.core.metrics import REFUNDS
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    Refund,
    RefundStatus,
    Ticket,
    TicketStatus,
    User,
    UserRole,
)
from app.db.session import get_session
from app.schemas.commerce import RefundCreate, RefundRead
from app.services.email_service import enqueue_refund_email
from app.services.utils import add_audit_log, as_utc, stable_hash, utcnow

router = APIRouter(tags=["refunds"])


@router.post("/refunds", response_model=RefundRead, status_code=status.HTTP_201_CREATED)
async def create_refund(
    request: RefundCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Refund:
    request_hash = stable_hash(request.model_dump())
    existing_result = await session.execute(
        select(Refund).where(Refund.idempotency_key == idempotency_key)
    )
    existing = existing_result.scalar_one_or_none()
    if existing:
        if existing.request_hash != request_hash or existing.user_id != user.id:
            raise ConflictError("IDEMPOTENCY_CONFLICT", "Idempotency key was already used")
        return existing
    order = await session.get(Order, request.order_id)
    if order is None or order.user_id != user.id:
        raise NotFoundError("ORDER_NOT_FOUND", "Order not found")
    if order.status is not OrderStatus.PAID:
        raise ConflictError("REFUND_NOT_ALLOWED", "Only paid orders can be refunded")
    event = await session.get(Event, order.event_id)
    if event is None or as_utc(event.starts_at) <= utcnow():
        raise ConflictError("REFUND_NOT_ALLOWED", "Refund is not allowed after event start")
    ticket_result = await session.execute(
        select(Ticket.status)
        .join(OrderItem, OrderItem.id == Ticket.order_item_id)
        .where(OrderItem.order_id == order.id)
    )
    ticket_statuses = list(ticket_result.scalars())
    if not ticket_statuses or any(item is not TicketStatus.ACTIVE for item in ticket_statuses):
        raise ConflictError("REFUND_NOT_ALLOWED", "Used or inactive tickets cannot be refunded")
    refund = Refund(
        order_id=order.id,
        user_id=user.id,
        amount=order.total_amount,
        reason=request.reason,
        status=RefundStatus.REQUESTED,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    session.add(refund)
    REFUNDS.labels(result="requested").inc()
    await session.commit()
    await session.refresh(refund)
    return refund


async def _refund_or_404(
    session: AsyncSession,
    refund_id: uuid.UUID,
    user: User,
    *,
    lock: bool = False,
) -> tuple[Refund, Order, Event]:
    query = (
        select(Refund, Order, Event)
        .join(Order, Order.id == Refund.order_id)
        .join(Event, Event.id == Order.event_id)
        .where(Refund.id == refund_id)
    )
    if lock:
        query = query.with_for_update(of=Refund)
    result = await session.execute(query)
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("REFUND_NOT_FOUND", "Refund not found")
    refund, order, event = row
    allowed = (
        refund.user_id == user.id
        or user.role is UserRole.ADMIN
        or (user.role is UserRole.ORGANIZER and event.organizer_id == user.id)
    )
    if not allowed:
        raise NotFoundError("REFUND_NOT_FOUND", "Refund not found")
    return refund, order, event


@router.get("/refunds/{refund_id}", response_model=RefundRead)
async def get_refund(
    refund_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Refund:
    refund, _, _ = await _refund_or_404(session, refund_id, user)
    return refund


@router.get("/users/me/refunds", response_model=list[RefundRead])
async def my_refunds(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[Refund]:
    result = await session.execute(
        select(Refund).where(Refund.user_id == user.id).order_by(Refund.created_at.desc())
    )
    return list(result.scalars())


@router.post("/refunds/{refund_id}/approve", response_model=RefundRead)
async def approve_refund(
    refund_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Refund:
    refund, order, event = await _refund_or_404(session, refund_id, user, lock=True)
    if user.role is UserRole.USER or (
        user.role is UserRole.ORGANIZER and event.organizer_id != user.id
    ):
        raise AccessDeniedError()
    if refund.status is RefundStatus.COMPLETED:
        return refund
    if refund.status is not RefundStatus.REQUESTED:
        raise ConflictError("REFUND_NOT_PROCESSABLE", "Refund is not awaiting approval")
    order_items_result = await session.execute(
        select(OrderItem).where(OrderItem.order_id == order.id)
    )
    order_items = list(order_items_result.scalars())
    event_seat_ids = [item.event_seat_id for item in order_items]
    seats_result = await session.execute(
        select(EventSeat)
        .where(EventSeat.id.in_(event_seat_ids))
        .order_by(EventSeat.id)
        .with_for_update()
    )
    for event_seat in seats_result.scalars():
        event_seat.status = EventSeatStatus.AVAILABLE
        event_seat.reservation_id = None
        event_seat.reserved_until = None
        event_seat.version += 1
    tickets_result = await session.execute(
        select(Ticket).where(Ticket.order_item_id.in_([item.id for item in order_items]))
    )
    for ticket in tickets_result.scalars():
        ticket.status = TicketStatus.REFUNDED
    payments_result = await session.execute(
        select(Payment).where(Payment.order_id == order.id, Payment.status == PaymentStatus.SUCCESS)
    )
    for payment in payments_result.scalars():
        payment.status = PaymentStatus.REFUNDED
    order.status = OrderStatus.REFUNDED
    refund.status = RefundStatus.COMPLETED
    refund.processed_at = utcnow()
    buyer = await session.get(User, order.user_id)
    if buyer is not None:
        enqueue_refund_email(
            session,
            user=buyer,
            order=order,
            event=event,
            refund=refund,
        )
    REFUNDS.labels(result="completed").inc()
    add_audit_log(
        session,
        user_id=user.id,
        action="refund.completed",
        entity_type="refund",
        entity_id=refund.id,
        details={"order_id": str(order.id), "amount": str(refund.amount)},
    )
    await session.commit()
    await session.refresh(refund)
    return refund


@router.post("/refunds/{refund_id}/reject", response_model=RefundRead)
async def reject_refund(
    refund_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Refund:
    refund, _, event = await _refund_or_404(session, refund_id, user, lock=True)
    if user.role is UserRole.USER or (
        user.role is UserRole.ORGANIZER and event.organizer_id != user.id
    ):
        raise AccessDeniedError()
    if refund.status is not RefundStatus.REQUESTED:
        raise ConflictError("REFUND_NOT_PROCESSABLE", "Refund is not awaiting approval")
    refund.status = RefundStatus.REJECTED
    refund.processed_at = utcnow()
    REFUNDS.labels(result="rejected").inc()
    await session.commit()
    await session.refresh(refund)
    return refund
