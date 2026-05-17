"""initial schema

Revision ID: 20260518_0001
Revises:
Create Date: 2026-05-18 04:50:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260518_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watchlist_symbols",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=True),
        sa.Column("sector", sa.String(length=128), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("priority_weight", sa.Integer(), server_default=sa.text("100"), nullable=False),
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
        sa.UniqueConstraint("ticker", name="uq_watchlist_symbols_ticker"),
    )
    op.create_index("ix_watchlist_symbols_enabled", "watchlist_symbols", ["enabled"])

    op.create_table(
        "news_sources",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("trust_level", sa.Integer(), nullable=False),
        sa.Column("fetch_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=True),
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
        sa.UniqueConstraint("name", name="uq_news_sources_name"),
    )
    op.create_index("ix_news_sources_enabled", "news_sources", ["enabled"])
    op.create_index("ix_news_sources_source_type", "news_sources", ["source_type"])

    op.create_table(
        "raw_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("source_item_id", sa.String(length=512), nullable=True),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("raw_title", sa.String(length=1024), nullable=False),
        sa.Column("raw_summary", sa.Text(), nullable=True),
        sa.Column("raw_body", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("content_fetch_status", sa.String(length=64), nullable=False),
        sa.Column("content_quality_score", sa.Integer(), nullable=True),
        sa.Column("canonical_url", sa.String(length=1024), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(["source_id"], ["news_sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("content_hash", name="uq_raw_items_content_hash"),
        sa.UniqueConstraint("source_id", "source_item_id", name="uq_raw_items_source_item"),
    )
    op.create_index("ix_raw_items_fetched_at", "raw_items", ["fetched_at"])
    op.create_index("ix_raw_items_published_at", "raw_items", ["published_at"])
    op.create_index("ix_raw_items_source_id", "raw_items", ["source_id"])

    op.create_table(
        "normalized_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("raw_item_id", sa.BigInteger(), nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_title", sa.String(length=1024), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("event_url", sa.String(length=1024), nullable=False),
        sa.Column("event_time", sa.DateTime(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_normalized_events_dedupe_key"),
    )
    op.create_index("ix_normalized_events_raw_item_id", "normalized_events", ["raw_item_id"])
    op.create_index("ix_normalized_events_ticker", "normalized_events", ["ticker"])
    op.create_index("ix_normalized_events_event_time", "normalized_events", ["event_time"])

    op.create_table(
        "candidate_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("normalized_event_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("rule_id", sa.String(length=128), nullable=False),
        sa.Column("rule_score", sa.Integer(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["normalized_event_id"], ["normalized_events.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "normalized_event_id",
            "rule_id",
            name="uq_candidate_events_normalized_event_rule",
        ),
    )
    op.create_index("ix_candidate_events_event_type", "candidate_events", ["event_type"])
    op.create_index(
        "ix_candidate_events_normalized_event_id", "candidate_events", ["normalized_event_id"]
    )

    op.create_table(
        "ai_assessments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("candidate_event_id", sa.BigInteger(), nullable=False),
        sa.Column("bullish_score", sa.Integer(), nullable=False),
        sa.Column("confidence_score", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("impact_horizon", sa.String(length=64), nullable=True),
        sa.Column("risk_flags_json", sa.JSON(), nullable=True),
        sa.Column("cn_title", sa.String(length=512), nullable=False),
        sa.Column("cn_summary", sa.Text(), nullable=False),
        sa.Column("cn_bullish_reason", sa.Text(), nullable=False),
        sa.Column("cn_risk_note", sa.Text(), nullable=True),
        sa.Column("evidence_summary", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["candidate_event_id"], ["candidate_events.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_assessments_candidate_event_id", "ai_assessments", ["candidate_event_id"]
    )
    op.create_index(
        "ix_ai_assessments_scores", "ai_assessments", ["bullish_score", "confidence_score"]
    )

    op.create_table(
        "push_decisions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ai_assessment_id", sa.BigInteger(), nullable=False),
        sa.Column("should_push", sa.Boolean(), nullable=False),
        sa.Column("decision_reason", sa.String(length=512), nullable=False),
        sa.Column("threshold_snapshot_json", sa.JSON(), nullable=False),
        sa.Column(
            "decided_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(["ai_assessment_id"], ["ai_assessments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ai_assessment_id", name="uq_push_decisions_ai_assessment"),
    )
    op.create_index("ix_push_decisions_decided_at", "push_decisions", ["decided_at"])
    op.create_index("ix_push_decisions_should_push", "push_decisions", ["should_push"])

    op.create_table(
        "email_deliveries",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("push_decision_id", sa.BigInteger(), nullable=False),
        sa.Column("recipient_group", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=512), nullable=False),
        sa.Column("body_snapshot", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["push_decision_id"], ["push_decisions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("push_decision_id", name="uq_email_deliveries_push_decision"),
    )
    op.create_index("ix_email_deliveries_status", "email_deliveries", ["status"])
    op.create_index("ix_email_deliveries_sent_at", "email_deliveries", ["sent_at"])


def downgrade() -> None:
    op.drop_index("ix_email_deliveries_sent_at", table_name="email_deliveries")
    op.drop_index("ix_email_deliveries_status", table_name="email_deliveries")
    op.drop_table("email_deliveries")
    op.drop_index("ix_push_decisions_should_push", table_name="push_decisions")
    op.drop_index("ix_push_decisions_decided_at", table_name="push_decisions")
    op.drop_table("push_decisions")
    op.drop_index("ix_ai_assessments_scores", table_name="ai_assessments")
    op.drop_index("ix_ai_assessments_candidate_event_id", table_name="ai_assessments")
    op.drop_table("ai_assessments")
    op.drop_index("ix_candidate_events_normalized_event_id", table_name="candidate_events")
    op.drop_index("ix_candidate_events_event_type", table_name="candidate_events")
    op.drop_table("candidate_events")
    op.drop_index("ix_normalized_events_event_time", table_name="normalized_events")
    op.drop_index("ix_normalized_events_ticker", table_name="normalized_events")
    op.drop_index("ix_normalized_events_raw_item_id", table_name="normalized_events")
    op.drop_table("normalized_events")
    op.drop_index("ix_raw_items_source_id", table_name="raw_items")
    op.drop_index("ix_raw_items_published_at", table_name="raw_items")
    op.drop_index("ix_raw_items_fetched_at", table_name="raw_items")
    op.drop_table("raw_items")
    op.drop_index("ix_news_sources_source_type", table_name="news_sources")
    op.drop_index("ix_news_sources_enabled", table_name="news_sources")
    op.drop_table("news_sources")
    op.drop_index("ix_watchlist_symbols_enabled", table_name="watchlist_symbols")
    op.drop_table("watchlist_symbols")
