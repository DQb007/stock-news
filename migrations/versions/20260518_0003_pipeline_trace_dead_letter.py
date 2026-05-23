"""add pipeline trace and dead letter tables

Revision ID: 20260518_0003
Revises: 20260518_0002
Create Date: 2026-05-18 20:10:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260518_0003"
down_revision = "20260518_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipeline_traces",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("trace_key", sa.String(length=128), nullable=False),
        sa.Column("job_id", sa.String(length=255), nullable=True),
        sa.Column("queue_name", sa.String(length=128), nullable=True),
        sa.Column("task_name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", sa.BigInteger(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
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
        sa.UniqueConstraint("trace_key", name="uq_pipeline_traces_trace_key"),
    )
    op.create_index("ix_pipeline_traces_status", "pipeline_traces", ["status"])
    op.create_index(
        "ix_pipeline_traces_task_status", "pipeline_traces", ["task_name", "status"]
    )
    op.create_index("ix_pipeline_traces_entity", "pipeline_traces", ["entity_type", "entity_id"])
    op.create_index("ix_pipeline_traces_finished_at", "pipeline_traces", ["finished_at"])

    op.create_table(
        "dead_letter_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("failed_job_id", sa.String(length=255), nullable=False),
        sa.Column("failed_queue", sa.String(length=128), nullable=False),
        sa.Column("task_name", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=64), server_default=sa.text("'open'"), nullable=False),
        sa.Column("exc_type", sa.String(length=255), nullable=True),
        sa.Column("exc_message", sa.Text(), nullable=True),
        sa.Column("traceback", sa.Text(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=True),
        sa.Column("replayed_job_id", sa.String(length=255), nullable=True),
        sa.Column("replayed_at", sa.DateTime(), nullable=True),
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
        sa.UniqueConstraint("failed_job_id", name="uq_dead_letter_jobs_failed_job_id"),
    )
    op.create_index("ix_dead_letter_jobs_status", "dead_letter_jobs", ["status"])
    op.create_index("ix_dead_letter_jobs_failed_queue", "dead_letter_jobs", ["failed_queue"])
    op.create_index("ix_dead_letter_jobs_created_at", "dead_letter_jobs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_dead_letter_jobs_created_at", table_name="dead_letter_jobs")
    op.drop_index("ix_dead_letter_jobs_failed_queue", table_name="dead_letter_jobs")
    op.drop_index("ix_dead_letter_jobs_status", table_name="dead_letter_jobs")
    op.drop_table("dead_letter_jobs")

    op.drop_index("ix_pipeline_traces_finished_at", table_name="pipeline_traces")
    op.drop_index("ix_pipeline_traces_entity", table_name="pipeline_traces")
    op.drop_index("ix_pipeline_traces_task_status", table_name="pipeline_traces")
    op.drop_index("ix_pipeline_traces_status", table_name="pipeline_traces")
    op.drop_table("pipeline_traces")
