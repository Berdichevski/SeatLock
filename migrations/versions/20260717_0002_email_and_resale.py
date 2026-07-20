"""Email outbox and repeat sale support.

Revision ID: 20260717_0002
Revises: 20260717_0001
"""

import sqlalchemy as sa
from alembic import op

revision = "20260717_0002"
down_revision = "20260717_0001"
branch_labels = None
depends_on = None


def _constraint_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {item["name"] for item in inspector.get_unique_constraints(table_name)}


def _index_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {item["name"] for item in inspector.get_indexes(table_name)}


def upgrade() -> None:
    constraints = _constraint_names("order_items")
    if "uq_order_items_event_seat_id" in constraints:
        op.drop_constraint("uq_order_items_event_seat_id", "order_items", type_="unique")
    if "uq_order_items_order_id" not in constraints:
        op.create_unique_constraint(
            "uq_order_items_order_id", "order_items", ["order_id", "event_seat_id"]
        )
    if "ix_order_items_event_seat_id" not in _index_names("order_items"):
        op.create_index("ix_order_items_event_seat_id", "order_items", ["event_seat_id"])

    op.create_table(
        "email_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient", sa.String(length=320), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("template", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "attempt_count >= 0", name=op.f("ck_email_outbox_attempt_count_non_negative")
        ),
        sa.CheckConstraint("max_attempts > 0", name=op.f("ck_email_outbox_max_attempts_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_outbox")),
    )
    op.create_index(
        "ix_email_outbox_status_next_attempt",
        "email_outbox",
        ["status", "next_attempt_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_email_outbox_status_next_attempt", table_name="email_outbox")
    op.drop_table("email_outbox")
    if "ix_order_items_event_seat_id" in _index_names("order_items"):
        op.drop_index("ix_order_items_event_seat_id", table_name="order_items")
    constraints = _constraint_names("order_items")
    if "uq_order_items_order_id" in constraints:
        op.drop_constraint("uq_order_items_order_id", "order_items", type_="unique")
    if "uq_order_items_event_seat_id" not in constraints:
        op.create_unique_constraint(
            "uq_order_items_event_seat_id", "order_items", ["event_seat_id"]
        )
