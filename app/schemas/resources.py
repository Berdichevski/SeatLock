import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.db.models.entities import EventStatus
from app.schemas.common import ORMModel


class VenueCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    address: str = Field(min_length=1, max_length=300)
    city: str = Field(min_length=1, max_length=120)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)


class VenueUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    address: str | None = Field(default=None, min_length=1, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)


class VenueRead(VenueCreate, ORMModel):
    id: int
    created_at: datetime
    updated_at: datetime


class HallCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class HallUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class HallRead(ORMModel):
    id: int
    venue_id: int
    name: str
    description: str | None
    capacity: int
    created_at: datetime
    updated_at: datetime


class SeatCreate(BaseModel):
    section: str = Field(default="Main", min_length=1, max_length=100)
    row: str = Field(min_length=1, max_length=20)
    number: str = Field(min_length=1, max_length=20)
    seat_type: str = Field(default="STANDARD", min_length=1, max_length=50)
    coordinates: dict[str, Any] | None = None
    is_active: bool = True


class SeatUpdate(BaseModel):
    section: str | None = Field(default=None, min_length=1, max_length=100)
    row: str | None = Field(default=None, min_length=1, max_length=20)
    number: str | None = Field(default=None, min_length=1, max_length=20)
    seat_type: str | None = Field(default=None, min_length=1, max_length=50)
    coordinates: dict[str, Any] | None = None
    is_active: bool | None = None


class SeatBulkCreate(BaseModel):
    seats: list[SeatCreate] = Field(min_length=1, max_length=10_000)

    @model_validator(mode="after")
    def unique_seats(self) -> "SeatBulkCreate":
        keys = [(seat.section, seat.row, seat.number) for seat in self.seats]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate section/row/number combinations")
        return self


class SeatRead(SeatCreate, ORMModel):
    id: int
    hall_id: int
    created_at: datetime
    updated_at: datetime


class EventCreate(BaseModel):
    hall_id: int
    title: str = Field(min_length=1, max_length=250)
    description: str | None = Field(default=None, max_length=20_000)
    category: str = Field(min_length=1, max_length=80)
    age_limit: int = Field(default=0, ge=0, le=21)
    starts_at: datetime
    ends_at: datetime
    sales_start_at: datetime
    sales_end_at: datetime
    base_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def valid_dates(self) -> "EventCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        if self.sales_end_at <= self.sales_start_at:
            raise ValueError("sales_end_at must be after sales_start_at")
        if self.sales_end_at > self.starts_at:
            raise ValueError("sales_end_at must not be after event start")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = Field(default=None, max_length=20_000)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    age_limit: int | None = Field(default=None, ge=0, le=21)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    sales_start_at: datetime | None = None
    sales_end_at: datetime | None = None


class EventRead(ORMModel):
    id: int
    organizer_id: uuid.UUID
    hall_id: int
    title: str
    description: str | None
    category: str
    age_limit: int
    starts_at: datetime
    ends_at: datetime
    sales_start_at: datetime
    sales_end_at: datetime
    status: EventStatus
    created_at: datetime
    updated_at: datetime


class PriceItem(BaseModel):
    seat_id: int
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class PriceAssignment(BaseModel):
    prices: list[PriceItem] = Field(min_length=1, max_length=10_000)

    @model_validator(mode="after")
    def unique_ids(self) -> "PriceAssignment":
        ids = [item.seat_id for item in self.prices]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate seat_ids")
        return self


class EventSeatPublic(BaseModel):
    id: int
    seat_id: int
    section: str
    row: str
    number: str
    seat_type: str
    coordinates: dict[str, Any] | None
    price: Decimal
    status: str


class SeatPreferences(BaseModel):
    section: str | None = None
    adjacent: bool = True
    closer_to_center: bool = True
    maximum_price_per_seat: Decimal | None = Field(default=None, ge=0)
    row: str | None = None
    seat_type: str | None = None


class SeatSearchRequest(BaseModel):
    count: int = Field(ge=1, le=10)
    preferences: SeatPreferences = Field(default_factory=SeatPreferences)


class SeatSearchResponse(BaseModel):
    seats: list[EventSeatPublic]
    total_amount: Decimal
    score: float
