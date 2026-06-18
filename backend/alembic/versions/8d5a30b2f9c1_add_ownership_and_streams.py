"""Add ownership, sessions and durable analytics.

Revision ID: 8d5a30b2f9c1
Revises: c95723bd69c5
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8d5a30b2f9c1"
down_revision: str | None = "c95723bd69c5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_index("ix_auth_sessions_user_expiry", "auth_sessions", ["user_id", "expires_at"])
    op.add_column("urls", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.add_column("urls", sa.Column("click_count", sa.BigInteger(), server_default="0", nullable=False))
    op.add_column("urls", sa.Column("is_custom_alias", sa.Boolean(), server_default="false", nullable=False))
    op.create_foreign_key("fk_urls_owner_id_users", "urls", "users", ["owner_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_urls_owner_created", "urls", ["owner_id", "created_at", "id"])
    op.execute("UPDATE urls SET is_custom_alias = (custom_alias IS NOT NULL)")
    op.create_table(
        "click_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("url_id", sa.Integer(), sa.ForeignKey("urls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("referrer", sa.Text(), nullable=True),
        sa.Column("referrer_host", sa.String(255), nullable=True),
        sa.Column("user_agent", sa.String(1024), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.UniqueConstraint("event_id", name="uq_click_events_event_id"),
    )
    op.create_index("ix_click_events_url_time", "click_events", ["url_id", "occurred_at", "id"])
    op.create_table(
        "analytics_outbox",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("url_id", sa.Integer(), sa.ForeignKey("urls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.create_index("ix_analytics_outbox_pending", "analytics_outbox", ["published_at", "created_at"])


def downgrade() -> None:
    op.drop_table("analytics_outbox")
    op.drop_table("click_events")
    op.drop_index("ix_urls_owner_created", table_name="urls")
    op.drop_constraint("fk_urls_owner_id_users", "urls", type_="foreignkey")
    op.drop_column("urls", "is_custom_alias")
    op.drop_column("urls", "click_count")
    op.drop_column("urls", "owner_id")
    op.drop_table("auth_sessions")
    op.drop_table("users")
