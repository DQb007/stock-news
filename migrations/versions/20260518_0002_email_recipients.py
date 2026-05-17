"""add email recipients

Revision ID: 20260518_0002
Revises: 20260518_0001
Create Date: 2026-05-18 07:20:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260518_0002"
down_revision = "20260518_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_recipients",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column(
            "recipient_group",
            sa.String(length=255),
            server_default=sa.text("'internal-team'"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_email_recipients_email"),
    )
    op.create_index(
        "ix_email_recipients_enabled_group",
        "email_recipients",
        ["enabled", "recipient_group"],
    )
    op.add_column(
        "email_deliveries",
        sa.Column("recipient_snapshot_json", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("email_deliveries", "recipient_snapshot_json")
    op.drop_index("ix_email_recipients_enabled_group", table_name="email_recipients")
    op.drop_table("email_recipients")
