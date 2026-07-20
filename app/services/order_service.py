import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.metrics import PAYMENTS
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    Reservation,
    ReservationItem,
    ReservationStatus,
    Ticket,
    TicketStatus,
    User,
)
from app.schemas.commerce import (
    OrderCreate,
    OrderItemRead,
    OrderRead,
    PaymentRead,
    PaymentRequest,
    TicketRead,
)
from app.services.email_service import enqueue_purchase_email
from app.services.utils import add_audit_log, as_utc, atomic, stable_hash, utcnow


def _assert_key_matches(actual_hash: str, expected_hash: str) -> None:
    if actual_hash != expected_hash:
        raise ConflictError(
            "IDEMPOTENCY_CONFLICT", "Idempotency key was already used with another request"
        )


async def create_order(
    session: AsyncSession,
    user_id: uuid.UUID,
    request: OrderCreate,
    idempotency_key: str,
) -> Order:
    request_hash = stable_hash(
        {"reservation_id": request.reservation_id, "currency": request.currency.upper()}
    )
    async with atomic(session):
        existing_result = await session.execute(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )
        existing = existing_result.scalar_one_or_none()
        if existing:
            _assert_key_matches(existing.request_hash, request_hash)
            if existing.user_id != user_id:
                raise ConflictError("IDEMPOTENCY_CONFLICT", "Idempotency key is unavailable")
            return existing

        reservation_result = await session.execute(
            select(Reservation).where(Reservation.id == request.reservation_id).with_for_update()
        )
        reservation = reservation_result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("RESERVATION_NOT_FOUND", "Reservation not found")
        if reservation.status is not ReservationStatus.ACTIVE:
            raise ConflictError("RESERVATION_NOT_ACTIVE", "Reservation is not active")
        if as_utc(reservation.expires_at) <= utcnow():
            raise ConflictError("RESERVATION_EXPIRED", "Reservation has expired")

        items_result = await session.execute(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id)
        )
        reservation_items = list(items_result.scalars())
        if not reservation_items:
            raise ConflictError("RESERVATION_EMPTY", "Reservation has no seats")
        total = sum((item.price for item in reservation_items), Decimal("0"))
        order = Order(
            user_id=user_id,
            event_id=reservation.event_id,
            reservation_id=reservation.id,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount=total,
            currency=request.currency.upper(),
            idempotency_key=idempotency_key,
            request_hash=request_hash,
        )
        session.add(order)
        await session.flush()
        session.add_all(
            [
                OrderItem(
                    order_id=order.id,
                    event_seat_id=item.event_seat_id,
                    price=item.price,
                    discount_amount=Decimal("0"),
                    final_price=item.price,
                )
                for item in reservation_items
            ]
        )
    return order


async def pay_order(
    session: AsyncSession,
    order_id: uuid.UUID,
    user_id: uuid.UUID,
    request: PaymentRequest,
    idempotency_key: str,
) -> Order:
    request_hash = stable_hash({"order_id": order_id, "outcome": request.outcome})
    async with atomic(session):
        existing_result = await session.execute(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        existing_payment = existing_result.scalar_one_or_none()
        if existing_payment:
            _assert_key_matches(existing_payment.request_hash, request_hash)
            if existing_payment.order_id != order_id:
                raise ConflictError("IDEMPOTENCY_CONFLICT", "Idempotency key is unavailable")
            existing_order = await session.get(Order, order_id)
            if existing_order is None or existing_order.user_id != user_id:
                raise NotFoundError("ORDER_NOT_FOUND", "Order not found")
            return existing_order

        order_result = await session.execute(
            select(Order).where(Order.id == order_id).with_for_update()
        )
        order = order_result.scalar_one_or_none()
        if order is None or order.user_id != user_id:
            raise NotFoundError("ORDER_NOT_FOUND", "Order not found")

        # Recheck after waiting on the order row to make same-key concurrent calls idempotent.
        existing_result = await session.execute(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        existing_payment = existing_result.scalar_one_or_none()
        if existing_payment:
            _assert_key_matches(existing_payment.request_hash, request_hash)
            return order
        if order.status is OrderStatus.PAID:
            raise ConflictError("ORDER_ALREADY_PAID", "Order is already paid")
        if order.status in {OrderStatus.CANCELLED, OrderStatus.REFUNDED}:
            raise ConflictError("ORDER_NOT_PAYABLE", "Order cannot be paid")

        reservation_result = await session.execute(
            select(Reservation).where(Reservation.id == order.reservation_id).with_for_update()
        )
        reservation = reservation_result.scalar_one()
        if reservation.status is not ReservationStatus.ACTIVE:
            raise ConflictError("RESERVATION_NOT_ACTIVE", "Reservation is not active")
        if as_utc(reservation.expires_at) <= utcnow():
            raise ConflictError("RESERVATION_EXPIRED", "Reservation has expired")

        items_result = await session.execute(
            select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
        )
        order_items = list(items_result.scalars())
        seat_ids = [item.event_seat_id for item in order_items]
        seats_result = await session.execute(
            select(EventSeat)
            .where(EventSeat.id.in_(seat_ids))
            .order_by(EventSeat.id)
            .with_for_update()
        )
        event_seats = list(seats_result.scalars())
        if len(event_seats) != len(order_items) or any(
            item.status is not EventSeatStatus.HELD or item.reservation_id != reservation.id
            for item in event_seats
        ):
            raise ConflictError("SEAT_NOT_AVAILABLE", "Reserved seats are no longer held")

        succeeds = (
            request.outcome == "success"
            if request.outcome is not None
            else settings.test_payment_success
        )
        payment = Payment(
            order_id=order.id,
            provider="test",
            amount=order.total_amount,
            status=PaymentStatus.SUCCESS if succeeds else PaymentStatus.FAILED,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            external_payment_id=f"test_{uuid.uuid4().hex}",
            error_code=None if succeeds else "TEST_PAYMENT_DECLINED",
            error_message=None if succeeds else "Payment was declined by the test provider",
        )
        session.add(payment)
        if not succeeds:
            order.status = OrderStatus.PAYMENT_FAILED
            PAYMENTS.labels(result="failed").inc()
            return order

        now = utcnow()
        order.status = OrderStatus.PAID
        order.paid_at = now
        reservation.status = ReservationStatus.CONVERTED_TO_ORDER
        for event_seat in event_seats:
            event_seat.status = EventSeatStatus.SOLD
            event_seat.reserved_until = None
            event_seat.version += 1
        tickets = [
            Ticket(
                order_item_id=item.id,
                ticket_number=f"SL-{uuid.uuid4().hex[:16].upper()}",
                qr_token=uuid.uuid4().hex,
                status=TicketStatus.ACTIVE,
                issued_at=now,
            )
            for item in order_items
        ]
        session.add_all(tickets)
        buyer = await session.get(User, order.user_id)
        event = await session.get(Event, order.event_id)
        if buyer is not None and event is not None:
            enqueue_purchase_email(
                session,
                user=buyer,
                order=order,
                event=event,
                ticket_numbers=[ticket.ticket_number for ticket in tickets],
            )
        PAYMENTS.labels(result="succeeded").inc()
        add_audit_log(
            session,
            user_id=user_id,
            action="payment.succeeded",
            entity_type="order",
            entity_id=order.id,
            details={"amount": str(order.total_amount), "currency": order.currency},
        )
    return order


async def cancel_order(
    session: AsyncSession, order_id: uuid.UUID, user_id: uuid.UUID, is_admin: bool = False
) -> Order:
    async with atomic(session):
        result = await session.execute(select(Order).where(Order.id == order_id).with_for_update())
        order = result.scalar_one_or_none()
        if order is None or (order.user_id != user_id and not is_admin):
            raise NotFoundError("ORDER_NOT_FOUND", "Order not found")
        if order.status is OrderStatus.CANCELLED:
            return order
        if order.status not in {OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED}:
            raise ConflictError("ORDER_NOT_CANCELLABLE", "Paid orders must use the refund flow")

        reservation = await session.get(Reservation, order.reservation_id, with_for_update=True)
        seats_result = await session.execute(
            select(EventSeat)
            .where(EventSeat.reservation_id == order.reservation_id)
            .order_by(EventSeat.id)
            .with_for_update()
        )
        for event_seat in seats_result.scalars():
            event_seat.status = EventSeatStatus.AVAILABLE
            event_seat.reservation_id = None
            event_seat.reserved_until = None
            event_seat.version += 1
        if reservation and reservation.status is ReservationStatus.ACTIVE:
            reservation.status = ReservationStatus.CANCELLED
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = utcnow()
        add_audit_log(
            session,
            user_id=user_id,
            action="order.cancelled",
            entity_type="order",
            entity_id=order.id,
        )
    return order


async def order_to_schema(session: AsyncSession, order: Order) -> OrderRead:
    items_result = await session.execute(
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
    )
    items = list(items_result.scalars())
    payments_result = await session.execute(
        select(Payment).where(Payment.order_id == order.id).order_by(Payment.created_at)
    )
    payments = list(payments_result.scalars())
    tickets_result = await session.execute(
        select(Ticket)
        .join(OrderItem, OrderItem.id == Ticket.order_item_id)
        .where(OrderItem.order_id == order.id)
        .order_by(Ticket.issued_at)
    )
    tickets = list(tickets_result.scalars())
    return OrderRead(
        id=order.id,
        user_id=order.user_id,
        event_id=order.event_id,
        reservation_id=order.reservation_id,
        status=order.status,
        total_amount=order.total_amount,
        currency=order.currency,
        created_at=order.created_at,
        updated_at=order.updated_at,
        paid_at=order.paid_at,
        cancelled_at=order.cancelled_at,
        items=[OrderItemRead.model_validate(item, from_attributes=True) for item in items],
        payments=[PaymentRead.model_validate(item) for item in payments],
        tickets=[TicketRead.model_validate(item) for item in tickets],
    )
