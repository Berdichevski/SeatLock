import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class Coordinates(BaseModel):
    x: float
    y: float


class HealthResponse(BaseModel):
    status: str
    database: str
    timestamp: datetime


class AuditLogRead(ORMModel):
    id: int
    user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str
    details: dict[str, Any] | None
    created_at: datetime


class MoneySummary(BaseModel):
    amount: Decimal = Field(ge=0)
    currency: str = Field(default="RUB", min_length=3, max_length=3)
