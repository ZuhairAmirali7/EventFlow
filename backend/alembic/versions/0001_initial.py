"""initial schema

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint("role IN ('attendee', 'organizer', 'admin')", name="ck_users_role"),
    )
    op.create_table(
        "events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String(220), nullable=False, unique=True),
        sa.Column("organizer_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("venue", sa.String(200), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("starts_at", TS, nullable=False),
        sa.Column("ends_at", TS, nullable=False),
        sa.Column("image_url", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("status IN ('draft', 'published', 'cancelled')", name="ck_events_status"),
        sa.CheckConstraint(
            "category IN ('music', 'tech', 'sports', 'arts', 'food', 'business', 'comedy', 'community')",
            name="ck_events_category",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_events_time_order"),
    )
    op.create_index("ix_events_status_starts_at", "events", ["status", "starts_at"])
    op.create_index("ix_events_organizer_id", "events", ["organizer_id"])
    op.create_table(
        "ticket_tiers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("price_cents", sa.Integer, nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("sold", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_per_order", sa.Integer, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.CheckConstraint("price_cents >= 0", name="ck_tiers_price_nonneg"),
        sa.CheckConstraint("capacity >= 0", name="ck_tiers_capacity_nonneg"),
        sa.CheckConstraint("sold >= 0 AND sold <= capacity", name="ck_tiers_sold_range"),
        sa.CheckConstraint("max_per_order BETWEEN 1 AND 10", name="ck_tiers_max_per_order"),
    )
    op.create_index("ix_ticket_tiers_event_id", "ticket_tiers", ["event_id"])
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("reference", sa.String(12), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("payment_status", sa.String(30), nullable=False),
        sa.Column("ticket_token", sa.String(64), nullable=False, unique=True),
        sa.Column("subtotal_cents", sa.Integer, nullable=False),
        sa.Column("fee_cents", sa.Integer, nullable=False),
        sa.Column("total_cents", sa.Integer, nullable=False),
        sa.Column("checked_in_at", TS),
        sa.Column("checked_in_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("cancelled_at", TS),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_bookings_user_idem"),
        sa.CheckConstraint("status IN ('confirmed', 'cancelled')", name="ck_bookings_status"),
        sa.CheckConstraint(
            "payment_status IN ('simulated_paid', 'simulated_refunded', 'simulated_failed')",
            name="ck_bookings_payment_status",
        ),
        sa.CheckConstraint("subtotal_cents >= 0 AND fee_cents >= 0 AND total_cents >= 0", name="ck_bookings_amounts"),
    )
    op.create_index("ix_bookings_user_created", "bookings", ["user_id", "created_at"])
    op.create_index("ix_bookings_event_id", "bookings", ["event_id"])
    op.create_table(
        "booking_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("booking_id", sa.Integer, sa.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tier_id", sa.Integer, sa.ForeignKey("ticket_tiers.id"), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("unit_price_cents", sa.Integer, nullable=False),
        sa.Column("subtotal_cents", sa.Integer, nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_items_quantity_pos"),
    )
    op.create_index("ix_booking_items_booking_id", "booking_items", ["booking_id"])
    op.create_index("ix_booking_items_tier_id", "booking_items", ["tier_id"])
    op.create_table(
        "check_ins",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("booking_id", sa.Integer, sa.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id"), nullable=False),
        sa.Column("checked_in_by", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_check_ins_event_id", "check_ins", ["event_id"])
    op.create_table(
        "activity_log",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("actor_role", sa.String(20)),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id", ondelete="SET NULL")),
        sa.Column("summary", sa.String(300), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_activity_created_at", "activity_log", ["created_at"])
    op.create_index("ix_activity_event_id", "activity_log", ["event_id"])


def downgrade() -> None:
    for t in ("activity_log", "check_ins", "booking_items", "bookings", "ticket_tiers", "events", "users"):
        op.drop_table(t)
