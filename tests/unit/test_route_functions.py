import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1.analytics import _analytics, _event_for_organizer
from app.api.v1.auth import login, logout, refresh, register, update_me
from app.api.v1.events import (
    _ensure_owner,
    _event_or_404,
    _public_seat,
    _validate_event_dates,
    assign_prices,
    cancel_event,
    close_sales,
    create_event,
    delete_event,
    get_event,
    get_event_seat,
    list_event_seats,
    list_events,
    open_sales,
    publish_event,
    search_event_seats,
    update_event,
)
from app.api.v1.refunds import _refund_or_404
from app.api.v1.tickets import _ticket_context
from app.api.v1.venues import _hall_or_404, _seat_or_404, _venue_or_404
from app.core.exceptions import AccessDeniedError, AuthenticationError, ConflictError, NotFoundError
from app.db.models.entities import (
    Event,
    EventSeat,
    Order,
    OrderItem,
    Refund,
    RefundStatus,
    Seat,
    Ticket,
    User,
)
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    UserUpdate,
)
from app.schemas.commerce import OrderCreate, PaymentRequest, ReservationCreate
from app.schemas.resources import (
    EventCreate,
    EventUpdate,
    PriceAssignment,
    PriceItem,
    SeatPreferences,
    SeatSearchRequest,
)
from app.services.order_service import create_order, pay_order
from app.services.reservation_service import create_reservation
from app.services.utils import stable_hash
from tests.unit.test_booking_services import seed_sale


async def test_auth_route_functions_directly(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    registration = RegisterRequest(
        email="direct-auth@example.com",
        password="strong-password",
        first_name="Direct",
        last_name="Auth",
    )
    async with session_factory() as session:
        user = await register(registration, session)
        user_id = user.id
    async with session_factory() as session:
        with pytest.raises(ConflictError):
            await register(registration, session)
        with pytest.raises(AuthenticationError):
            await login(LoginRequest(email=registration.email, password="wrong-password"), session)
        pair = await login(
            LoginRequest(email=registration.email, password=registration.password), session
        )
    async with session_factory() as session:
        rotated = await refresh(RefreshRequest(refresh_token=pair.refresh_token), session)
    async with session_factory() as session:
        with pytest.raises(AuthenticationError):
            await refresh(RefreshRequest(refresh_token=pair.refresh_token), session)
        await logout(LogoutRequest(refresh_token=rotated.refresh_token), session)
    async with session_factory() as session:
        stored = await session.get(User, user_id)
        assert stored
        updated = await update_me(UserUpdate(first_name="Changed"), stored, session)
        assert updated.first_name == "Changed"
        stored.is_active = False
        await session.commit()
    async with session_factory() as session:
        with pytest.raises(AuthenticationError, match="inactive"):
            await login(
                LoginRequest(email=registration.email, password=registration.password), session
            )


async def test_private_route_helpers_and_analytics(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, other_id, event_id, seat_ids = await seed_sale(session_factory)
    async with session_factory() as session:
        reservation = await create_reservation(
            session, user_id, ReservationCreate(event_id=event_id, seat_ids=[seat_ids[0]])
        )
    async with session_factory() as session:
        order = await create_order(
            session,
            user_id,
            OrderCreate(reservation_id=reservation.id),
            "helper-order-key",
        )
        order_id = order.id
    async with session_factory() as session:
        await pay_order(
            session,
            order_id,
            user_id,
            PaymentRequest(outcome="success"),
            "helper-payment-key",
        )
    async with session_factory() as session:
        event = await _event_or_404(session, event_id)
        user = await session.get(User, user_id)
        other = await session.get(User, other_id)
        assert user and other
        event.organizer_id = user.id
        await session.commit()
    async with session_factory() as session:
        event = await _event_or_404(session, event_id)
        user = await session.get(User, user_id)
        other = await session.get(User, other_id)
        assert user and other
        _ensure_owner(event, user)
        with pytest.raises(AccessDeniedError):
            _ensure_owner(event, other)
        _validate_event_dates(event)
        original_end = event.ends_at
        event.ends_at = event.starts_at
        with pytest.raises(ConflictError):
            _validate_event_dates(event)
        event.ends_at = original_end
        seat_row = await session.execute(
            select(EventSeat, Seat)
            .join(Seat, Seat.id == EventSeat.seat_id)
            .where(EventSeat.event_id == event_id)
            .limit(1)
        )
        event_seat, seat = seat_row.one()
        assert _public_seat(event_seat, seat).status in {"AVAILABLE", "UNAVAILABLE"}
        venue_id = (await _hall_or_404(session, event.hall_id)).venue_id
        assert (await _venue_or_404(session, venue_id)).id == venue_id
        assert (await _seat_or_404(session, seat.id)).id == seat.id
        with pytest.raises(NotFoundError):
            await _event_or_404(session, 999999)
        with pytest.raises(NotFoundError):
            await _venue_or_404(session, 999999)
        with pytest.raises(NotFoundError):
            await _hall_or_404(session, 999999)
        with pytest.raises(NotFoundError):
            await _seat_or_404(session, 999999)

    async with session_factory() as session:
        ticket = await session.scalar(
            select(Ticket).join(OrderItem).where(OrderItem.order_id == order_id)
        )
        assert ticket
        ticket_context = await _ticket_context(session, ticket.id)
        assert ticket_context[0].id == ticket.id
        with pytest.raises(NotFoundError):
            await _ticket_context(session, uuid.uuid4())
        order = await session.get(Order, order_id)
        event = await session.get(Event, event_id)
        user = await session.get(User, user_id)
        assert order and event and user
        refund = Refund(
            order_id=order.id,
            user_id=user.id,
            amount=order.total_amount,
            reason="Direct helper",
            status=RefundStatus.REQUESTED,
            idempotency_key="helper-refund-key",
            request_hash=stable_hash({"helper": True}),
        )
        session.add(refund)
        await session.commit()
        context = await _refund_or_404(session, refund.id, user)
        assert context[0].id == refund.id
        report = await _analytics(session, event)
        assert report.sold_tickets == 1
        event.organizer_id = user.id
        await session.commit()
        assert (await _event_for_organizer(session, event.id, user)).id == event.id
        outsider = await session.get(User, other_id)
        assert outsider
        with pytest.raises(AccessDeniedError):
            await _event_for_organizer(session, event.id, outsider)
        with pytest.raises(NotFoundError):
            await _refund_or_404(session, uuid.uuid4(), user)


def test_event_date_sales_validation_branch() -> None:
    now = datetime.now(UTC)
    event = Event(
        organizer_id=uuid.uuid4(),
        hall_id=1,
        title="Dates",
        category="test",
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=1, hours=1),
        sales_start_at=now,
        sales_end_at=now - timedelta(seconds=1),
    )
    with pytest.raises(ConflictError, match="sales period"):
        _validate_event_dates(event)


async def test_event_route_functions_directly(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, _, existing_event_id, seat_ids = await seed_sale(session_factory)
    now = datetime.now(UTC)
    async with session_factory() as session:
        organizer = await session.get(User, user_id)
        existing_event = await session.get(Event, existing_event_id)
        assert organizer and existing_event
        request = EventCreate(
            hall_id=existing_event.hall_id,
            title="Direct event route",
            category="direct",
            starts_at=now + timedelta(days=5),
            ends_at=now + timedelta(days=5, hours=2),
            sales_start_at=now - timedelta(minutes=1),
            sales_end_at=now + timedelta(days=4),
            base_price="200.00",
        )
        event = await create_event(request, organizer, session)
        event_id = event.id
        edited = await update_event(
            event_id, EventUpdate(title="Direct event edited"), organizer, session
        )
        assert edited.title == "Direct event edited"
        priced = await assign_prices(
            event_id,
            PriceAssignment(prices=[PriceItem(seat_id=seat_ids[0], price="300.00")]),
            organizer,
            session,
        )
        assert priced[0].price == 300
        published = await publish_event(event_id, organizer, session)
        assert (await get_event(event_id, session)).id == published.id
        public = await list_events(
            page=1,
            page_size=20,
            sort="starts_at",
            category="direct",
            city=None,
            venue_id=None,
            starts_from=None,
            starts_to=None,
            max_price=None,
            has_available_seats=True,
            session=session,
        )
        assert public[0].id == event_id
        seats = await list_event_seats(
            event_id,
            page=1,
            page_size=100,
            section=None,
            available_only=True,
            session=session,
        )
        assert len(seats) == 4
        assert (await get_event_seat(event_id, seats[0].id, session)).id == seats[0].id
        adjacent = await search_event_seats(
            event_id,
            SeatSearchRequest(count=2, preferences=SeatPreferences(adjacent=True)),
            session,
        )
        assert len(adjacent.seats) == 2
        non_adjacent = await search_event_seats(
            event_id,
            SeatSearchRequest(count=1, preferences=SeatPreferences(adjacent=False)),
            session,
        )
        assert len(non_adjacent.seats) == 1
        assert (await open_sales(event_id, organizer, session)).status.value == "SALES_OPEN"
        assert (await close_sales(event_id, organizer, session)).status.value == "SALES_CLOSED"
        assert (await cancel_event(event_id, organizer, session)).status.value == "CANCELLED"

        disposable = await create_event(
            EventCreate(
                hall_id=existing_event.hall_id,
                title="Direct disposable",
                category="direct",
                starts_at=now + timedelta(days=6),
                ends_at=now + timedelta(days=6, hours=1),
                sales_start_at=now,
                sales_end_at=now + timedelta(days=5),
            ),
            organizer,
            session,
        )
        await delete_event(disposable.id, organizer, session)
        assert await session.get(Event, disposable.id) is None
