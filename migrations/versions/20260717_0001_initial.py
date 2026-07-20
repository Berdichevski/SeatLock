"""Initial SeatLock schema.

Revision ID: 20260717_0001
Revises:
"""

from alembic import op

from app.db import models  # noqa: F401
from app.db.base import Base

revision = "20260717_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    initial_table_names = [
        "users",
        "refresh_tokens",
        "venues",
        "halls",
        "seats",
        "events",
        "reservations",
        "event_seats",
        "reservation_items",
        "orders",
        "order_items",
        "payments",
        "tickets",
        "promo_codes",
        "refunds",
        "audit_logs",
    ]
    Base.metadata.create_all(
        bind=op.get_bind(), tables=[Base.metadata.tables[name] for name in initial_table_names]
    )


def downgrade() -> None:
    initial_table_names = [name for name in Base.metadata.tables if name != "email_outbox"]
    Base.metadata.drop_all(
        bind=op.get_bind(), tables=[Base.metadata.tables[name] for name in initial_table_names]
    )
