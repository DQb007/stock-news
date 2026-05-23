from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )


class WatchlistSymbol(TimestampMixin, Base):
    __tablename__ = "watchlist_symbols"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    aliases: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("1"))
    priority_weight: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("100")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("ticker", name="uq_watchlist_symbols_ticker"),
        Index("ix_watchlist_symbols_enabled", "enabled"),
    )


class NewsSource(TimestampMixin, Base):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    trust_level: Mapped[int] = mapped_column(Integer, nullable=False)
    fetch_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("1"))
    config_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    raw_items: Mapped[list[RawItem]] = relationship(back_populates="source")

    __table_args__ = (
        UniqueConstraint("name", name="uq_news_sources_name"),
        Index("ix_news_sources_enabled", "enabled"),
        Index("ix_news_sources_source_type", "source_type"),
    )


class EmailRecipient(TimestampMixin, Base):
    __tablename__ = "email_recipients"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recipient_group: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("'internal-team'")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("1"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("email", name="uq_email_recipients_email"),
        Index("ix_email_recipients_enabled_group", "enabled", "recipient_group"),
    )


class RawItem(TimestampMixin, Base):
    __tablename__ = "raw_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("news_sources.id", ondelete="RESTRICT"), nullable=False
    )
    source_item_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    raw_title: Mapped[str] = mapped_column(String(1024), nullable=False)
    raw_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_fetch_status: Mapped[str] = mapped_column(String(64), nullable=False)
    content_quality_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    source: Mapped[NewsSource] = relationship(back_populates="raw_items")
    normalized_events: Mapped[list[NormalizedEvent]] = relationship(
        back_populates="raw_item", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("content_hash", name="uq_raw_items_content_hash"),
        UniqueConstraint("source_id", "source_item_id", name="uq_raw_items_source_item"),
        Index("ix_raw_items_fetched_at", "fetched_at"),
        Index("ix_raw_items_published_at", "published_at"),
        Index("ix_raw_items_source_id", "source_id"),
    )


class NormalizedEvent(TimestampMixin, Base):
    __tablename__ = "normalized_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    raw_item_id: Mapped[int] = mapped_column(
        ForeignKey("raw_items.id", ondelete="CASCADE"), nullable=False
    )
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(1024), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    event_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    event_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(128), nullable=False)

    raw_item: Mapped[RawItem] = relationship(back_populates="normalized_events")
    candidate_events: Mapped[list[CandidateEvent]] = relationship(
        back_populates="normalized_event", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_normalized_events_dedupe_key"),
        Index("ix_normalized_events_raw_item_id", "raw_item_id"),
        Index("ix_normalized_events_ticker", "ticker"),
        Index("ix_normalized_events_event_time", "event_time"),
    )


class CandidateEvent(TimestampMixin, Base):
    __tablename__ = "candidate_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    normalized_event_id: Mapped[int] = mapped_column(
        ForeignKey("normalized_events.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_score: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    normalized_event: Mapped[NormalizedEvent] = relationship(back_populates="candidate_events")
    ai_assessments: Mapped[list[AIAssessment]] = relationship(
        back_populates="candidate_event", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint(
            "normalized_event_id", "rule_id", name="uq_candidate_events_normalized_event_rule"
        ),
        Index("ix_candidate_events_event_type", "event_type"),
        Index("ix_candidate_events_normalized_event_id", "normalized_event_id"),
    )


class AIAssessment(TimestampMixin, Base):
    __tablename__ = "ai_assessments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    candidate_event_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_events.id", ondelete="CASCADE"), nullable=False
    )
    bullish_score: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence_score: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    impact_horizon: Mapped[str | None] = mapped_column(String(64), nullable=True)
    risk_flags_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    cn_title: Mapped[str] = mapped_column(String(512), nullable=False)
    cn_summary: Mapped[str] = mapped_column(Text, nullable=False)
    cn_bullish_reason: Mapped[str] = mapped_column(Text, nullable=False)
    cn_risk_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(128), nullable=False)

    candidate_event: Mapped[CandidateEvent] = relationship(back_populates="ai_assessments")
    push_decision: Mapped[PushDecision | None] = relationship(
        back_populates="ai_assessment", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_ai_assessments_candidate_event_id", "candidate_event_id"),
        Index("ix_ai_assessments_scores", "bullish_score", "confidence_score"),
    )


class PushDecision(Base):
    __tablename__ = "push_decisions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ai_assessment_id: Mapped[int] = mapped_column(
        ForeignKey("ai_assessments.id", ondelete="CASCADE"), nullable=False
    )
    should_push: Mapped[bool] = mapped_column(Boolean, nullable=False)
    decision_reason: Mapped[str] = mapped_column(String(512), nullable=False)
    threshold_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    ai_assessment: Mapped[AIAssessment] = relationship(back_populates="push_decision")
    email_delivery: Mapped[EmailDelivery | None] = relationship(
        back_populates="push_decision", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("ai_assessment_id", name="uq_push_decisions_ai_assessment"),
        Index("ix_push_decisions_decided_at", "decided_at"),
        Index("ix_push_decisions_should_push", "should_push"),
    )


class EmailDelivery(Base):
    __tablename__ = "email_deliveries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    push_decision_id: Mapped[int] = mapped_column(
        ForeignKey("push_decisions.id", ondelete="CASCADE"), nullable=False
    )
    recipient_group: Mapped[str] = mapped_column(String(255), nullable=False)
    recipient_snapshot_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    body_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    push_decision: Mapped[PushDecision] = relationship(back_populates="email_delivery")

    __table_args__ = (
        UniqueConstraint("push_decision_id", name="uq_email_deliveries_push_decision"),
        Index("ix_email_deliveries_status", "status"),
        Index("ix_email_deliveries_sent_at", "sent_at"),
    )


class PipelineTrace(Base):
    __tablename__ = "pipeline_traces"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trace_key: Mapped[str] = mapped_column(String(128), nullable=False)
    job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    queue_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    task_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    payload_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    result_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("trace_key", name="uq_pipeline_traces_trace_key"),
        Index("ix_pipeline_traces_status", "status"),
        Index("ix_pipeline_traces_task_status", "task_name", "status"),
        Index("ix_pipeline_traces_entity", "entity_type", "entity_id"),
        Index("ix_pipeline_traces_finished_at", "finished_at"),
    )


class DeadLetterJob(Base):
    __tablename__ = "dead_letter_jobs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    failed_job_id: Mapped[str] = mapped_column(String(255), nullable=False)
    failed_queue: Mapped[str] = mapped_column(String(128), nullable=False)
    task_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("'open'"))
    exc_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    exc_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    traceback: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    replayed_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    replayed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("failed_job_id", name="uq_dead_letter_jobs_failed_job_id"),
        Index("ix_dead_letter_jobs_status", "status"),
        Index("ix_dead_letter_jobs_failed_queue", "failed_queue"),
        Index("ix_dead_letter_jobs_created_at", "created_at"),
    )


class AdminUser(TimestampMixin, Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("1"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("email", name="uq_admin_users_email"),
        Index("ix_admin_users_role", "role"),
        Index("ix_admin_users_enabled", "enabled"),
    )


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    request_ip: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    before_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    after_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        Index("ix_admin_audit_logs_actor", "actor_user_id"),
        Index("ix_admin_audit_logs_action", "action"),
        Index("ix_admin_audit_logs_resource", "resource_type", "resource_id"),
        Index("ix_admin_audit_logs_status", "status"),
        Index("ix_admin_audit_logs_created_at", "created_at"),
    )
