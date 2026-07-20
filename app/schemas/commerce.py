import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.db.models.entities import (
    OrderStatus,
    PaymentStatus,
    RefundStatus,
    ReservationStatus,
    TicketStatus,
)
from app.schemas.common import ORMModel


class ReservationCreate(BaseModel):
    event_id: int
    seat_ids: list[int] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_ids(self) -> "ReservationCreate":
        if len(self.seat_ids) != len(set(self.seat_ids)):
            raise ValueError("Duplicate seat_ids")
        return self


class ReservationItemRead(BaseModel):
    event_seat_id: int
    seat_id: int
    section: str
    row: str
    number: str
    price: Decimal


class ReservationRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    event_id: int
    status: ReservationStatus
    expires_at: datetime
    created_at: datetime
    items: list[ReservationItemRead]
    total_amount: Decimal


class OrderCreate(BaseModel):
    reservation_id: uuid.UUID
    currency: str = Field(default="RUB", min_length=3, max_length=3)


class PaymentRequest(BaseModel):
    outcome: str | None = Field(default=None, pattern="^(success|failure)$")


class OrderItemRead(BaseModel):
    id: int
    event_seat_id: int
    price: Decimal
    discount_amount: Decimal
    final_price: Decimal


class PaymentRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    provider: str
    amount: Decimal
    status: PaymentStatus
    error_code: str | None
    error_message: str | None
    created_at: datetime


class TicketRead(ORMModel):
    id: uuid.UUID
    order_item_id: int
    ticket_number: str
    qr_token: str
    status: TicketStatus
    issued_at: datetime
    used_at: datetime | None


class OrderRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    event_id: int
    reservation_id: uuid.UUID
    status: OrderStatus
    total_amount: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime
    paid_at: datetime | None
    cancelled_at: datetime | None
    items: list[OrderItemRead]
    payments: list[PaymentRead] = Field(default_factory=list)
    tickets: list[TicketRead] = Field(default_factory=list)


class RefundCreate(BaseModel):
    order_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class RefundRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    user_id: uuid.UUID
    amount: Decimal
    reason: str
    status: RefundStatus
    created_at: datetime
    processed_at: datetime | None


class EventAnalytics(BaseModel):
    event_id: int
    total_seats: int
    sold_tickets: int
    available_seats: int
    occupancy_percent: float
    revenue: Decimal
    average_ticket_price: Decimal
    active_reservations: int
    refunds: int
    conversion_percent: float
