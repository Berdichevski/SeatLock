import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.exceptions import AccessDeniedError, ConflictError, NotFoundError
from app.db.models.entities import (
    Event,
    Order,
    OrderItem,
    Ticket,
    TicketStatus,
    User,
    UserRole,
)
from app.db.session import get_session
from app.schemas.commerce import TicketRead
from app.services.utils import utcnow

router = APIRouter(tags=["tickets"])


async def _ticket_context(
    session: AsyncSession, ticket_id: uuid.UUID
) -> tuple[Ticket, Order, Event]:
    result = await session.execute(
        select(Ticket, Order, Event)
        .join(OrderItem, OrderItem.id == Ticket.order_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Event, Event.id == Order.event_id)
        .where(Ticket.id == ticket_id)
    )
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("TICKET_NOT_FOUND", "Ticket not found")
    return row[0], row[1], row[2]


@router.get("/tickets/{ticket_id}", response_model=TicketRead)
async def get_ticket(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Ticket:
    ticket, order, _ = await _ticket_context(session, ticket_id)
    if order.user_id != user.id and user.role is not UserRole.ADMIN:
        raise NotFoundError("TICKET_NOT_FOUND", "Ticket not found")
    return ticket


@router.get("/tickets/{ticket_id}/download", response_class=PlainTextResponse)
async def download_ticket(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> str:
    ticket, order, event = await _ticket_context(session, ticket_id)
    if order.user_id != user.id and user.role is not UserRole.ADMIN:
        raise NotFoundError("TICKET_NOT_FOUND", "Ticket not found")
    return (
        f"SeatLock electronic ticket\n"
        f"Ticket: {ticket.ticket_number}\n"
        f"Event: {event.title}\n"
        f"Starts: {event.starts_at.isoformat()}\n"
        f"Validation token: {ticket.qr_token}\n"
    )


@router.get("/users/me/tickets", response_model=list[TicketRead])
async def my_tickets(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[Ticket]:
    result = await session.execute(
        select(Ticket)
        .join(OrderItem, OrderItem.id == Ticket.order_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user.id)
        .order_by(Ticket.issued_at.desc())
    )
    return list(result.scalars())


@router.post("/tickets/{ticket_id}/validate", response_model=TicketRead)
async def validate_ticket(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Ticket:
    ticket, _, event = await _ticket_context(session, ticket_id)
    if user.role is not UserRole.ADMIN and (
        user.role is not UserRole.ORGANIZER or event.organizer_id != user.id
    ):
        raise AccessDeniedError()
    if ticket.status is not TicketStatus.ACTIVE:
        raise ConflictError("TICKET_NOT_ACTIVE", "Ticket is not active")
    ticket.status = TicketStatus.USED
    ticket.used_at = utcnow()
    await session.commit()
    await session.refresh(ticket)
    return ticket
