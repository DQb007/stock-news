from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from stock_news.config import Settings
from stock_news.models import (
    AIAssessment,
    CandidateEvent,
    DeadLetterJob,
    EmailDelivery,
    PipelineTrace,
    PushDecision,
    RawItem,
)
from stock_news.queues import DEFAULT_QUEUES, redis_connection
from stock_news.tracing import (
    dead_letter_status_counts,
    trace_status_counts,
    trace_task_counts,
)


def monitoring_summary(session: Session, settings: Settings) -> dict[str, object]:
    return {
        "queues": _queue_counts(settings),
        "raw_items": _count(session, RawItem),
        "candidate_events": _count(session, CandidateEvent),
        "ai_assessments": _count(session, AIAssessment),
        "push_decisions": {
            "total": _count(session, PushDecision),
            "approved": session.scalar(
                select(func.count()).select_from(PushDecision).where(PushDecision.should_push.is_(True))
            )
            or 0,
        },
        "decision_reasons": _decision_reason_counts(session),
        "email_statuses": _email_status_counts(session),
        "pipeline_traces": {
            "total": _count(session, PipelineTrace),
            "statuses": trace_status_counts(session),
            "tasks": trace_task_counts(session),
            "recent_failures": _recent_trace_failures(session),
        },
        "dead_letters": {
            "total": _count(session, DeadLetterJob),
            "statuses": dead_letter_status_counts(session),
            "recent_open": _recent_dead_letters(session),
        },
    }


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _queue_counts(settings: Settings) -> list[dict[str, object]]:
    connection = redis_connection(settings)
    from rq import Queue

    return [
        {"queue": queue_name, "count": len(Queue(queue_name, connection=connection))}
        for queue_name in DEFAULT_QUEUES
    ]


def _decision_reason_counts(session: Session) -> list[dict[str, object]]:
    rows = session.execute(
        select(PushDecision.decision_reason, func.count())
        .group_by(PushDecision.decision_reason)
        .order_by(func.count().desc())
        .limit(20)
    )
    return [{"reason": reason, "count": int(count)} for reason, count in rows]


def _email_status_counts(session: Session) -> list[dict[str, object]]:
    rows = session.execute(
        select(EmailDelivery.status, func.count())
        .group_by(EmailDelivery.status)
        .order_by(func.count().desc())
    )
    return [{"status": status, "count": int(count)} for status, count in rows]


def _recent_trace_failures(session: Session) -> list[dict[str, object]]:
    rows = session.scalars(
        select(PipelineTrace)
        .where(PipelineTrace.status == "failed")
        .order_by(PipelineTrace.finished_at.desc())
        .limit(10)
    )
    return [
        {
            "id": trace.id,
            "job_id": trace.job_id,
            "task_name": trace.task_name,
            "entity_type": trace.entity_type,
            "entity_id": trace.entity_id,
            "error_message": trace.error_message,
            "finished_at": trace.finished_at.isoformat() if trace.finished_at else None,
        }
        for trace in rows
    ]


def _recent_dead_letters(session: Session) -> list[dict[str, object]]:
    rows = session.scalars(
        select(DeadLetterJob)
        .where(DeadLetterJob.status == "open")
        .order_by(DeadLetterJob.created_at.desc())
        .limit(10)
    )
    return [
        {
            "id": dead_letter.id,
            "failed_job_id": dead_letter.failed_job_id,
            "failed_queue": dead_letter.failed_queue,
            "task_name": dead_letter.task_name,
            "exc_type": dead_letter.exc_type,
            "exc_message": dead_letter.exc_message,
            "created_at": dead_letter.created_at.isoformat()
            if dead_letter.created_at
            else None,
        }
        for dead_letter in rows
    ]
