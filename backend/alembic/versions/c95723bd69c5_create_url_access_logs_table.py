"""create url_access_logs table

Revision ID: c95723bd69c5
Revises: 0223295ea1a0
Create Date: 2026-08-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c95723bd69c5"
down_revision: Union[str, None] = "0223295ea1a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "url_access_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("short_code", sa.String(length=64), nullable=False),
        sa.Column(
            "accessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("referrer", sa.String(length=2048), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
    )
    op.create_index(
        op.f("ix_url_access_logs_short_code"), "url_access_logs", ["short_code"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_url_access_logs_short_code"), table_name="url_access_logs")
    op.drop_table("url_access_logs")
