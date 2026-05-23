from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from stock_news.models import DeadLetterJob, PipelineTrace

TASK_ENTITY_FIELDS = {
    "enrich_raw_item": ("raw_item", "raw_item_id"),
    "normalize_raw_item": ("raw_item", "raw_item_id"),
    "filter_candidate_event": ("normalized_event", "normalized_event_id"),
    "assess_candidate_event": ("candidate_event", "candidate_event_id"),
    "decide_ai_assessment": ("ai_assessment", "ai_assessment_id"),
    "send_push_email": ("push_decision", "push_decision_id"),
}


@dataclass(frozen=True)
class TraceContext:
    trace_key: str
    job_id: str | None
    queue_name: str | None
    task_name: str
    payload: dict[str, Any]


def trace_to_dict(trace: PipelineTrace) -> dict[str, object]:
    return {
        "id": trace.id,
        "trace_key": trace.trace_key,
        "job_id": trace.job_id,
        "queue_name": trace.queue_name,
        "task_name": trace.task_name,
        "status": trace.status,
        "entity_type": trace.entity_type,
        "entity_id": trace.entity_id,
        "payload_json": trace.payload_json,
        "result_json": trace.result_json,
        "error_message": trace.error_message,
        "started_at": trace.started_at.isoformat() if trace.started_at else None,
        "finished_at": trace.finished_at.isoformat() if trace.finished_at else None,
        "duration_ms": trace.duration_ms,
        "created_at": trace.created_at.isoformat() if trace.created_at else None,
        "updated_at": trace.updated_at.isoformat() if trace.updated_at else None,
    }


def dead_letter_to_dict(dead_letter: DeadLetterJob) -> dict[str, object]:
    return {
        "id": dead_letter.id,
        "failed_job_id": dead_letter.failed_job_id,
        "failed_queue": dead_letter.failed_queue,
        "task_name": dead_letter.task_name,
        "status": dead_letter.status,
        "exc_type": dead_letter.exc_type,
        "exc_message": dead_letter.exc_message,
        "payload_json": dead_letter.payload_json,
        "replayed_job_id": dead_letter.replayed_job_id,
        "replayed_at": dead_letter.replayed_at.isoformat() if dead_letter.replayed_at else None,
        "created_at": dead_letter.created_at.isoformat() if dead_letter.created_at else None,
        "updated_at": dead_letter.updated_at.isoformat() if dead_letter.updated_at else None,
    }


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _entity_from_payload(task_name: str, payload: dict[str, Any]) -> tuple[str | None, int | None]:
    entity = TASK_ENTITY_FIELDS.get(task_name)
    if entity is None:
        return None, None
    entity_type, key = entity
    raw_value = payload.get(key)
    if raw_value is None:
        return entity_type, None
    return entity_type, int(raw_value)


def begin_trace(session: Session, context: TraceContext) -> PipelineTrace:
    now = _now()
    entity_type, entity_id = _entity_from_payload(context.task_name, context.payload)
    trace = session.scalar(
        select(PipelineTrace).where(PipelineTrace.trace_key == context.trace_key)
    )
    if trace is None:
        trace = PipelineTrace(
            trace_key=context.trace_key,
            job_id=context.job_id,
            queue_name=context.queue_name,
            task_name=context.task_name,
            status="running",
            entity_type=entity_type,
            entity_id=entity_id,
            payload_json=context.payload,
            started_at=now,
        )
        session.add(trace)
    else:
        trace.job_id = context.job_id
        trace.queue_name = context.queue_name
        trace.task_name = context.task_name
        trace.status = "running"
        trace.entity_type = entity_type
        trace.entity_id = entity_id
        trace.payload_json = context.payload
        trace.result_json = None
        trace.error_message = None
        trace.started_at = now
        trace.finished_at = None
        trace.duration_ms = None
    session.commit()
    session.refresh(trace)
    return trace


def finish_trace(session: Session, trace: PipelineTrace, result: dict[str, Any]) -> PipelineTrace:
    finished_at = _now()
    trace.status = "succeeded"
    trace.result_json = result
    trace.error_message = None
    trace.finished_at = finished_at
    if trace.started_at:
        trace.duration_ms = int((finished_at - trace.started_at).total_seconds() * 1000)
    session.commit()
    session.refresh(trace)
    return trace


def fail_trace(session: Session, trace: PipelineTrace, error: BaseException) -> PipelineTrace:
    finished_at = _now()
    trace.status = "failed"
    trace.error_message = str(error)[:2000]
    trace.finished_at = finished_at
    if trace.started_at:
        trace.duration_ms = int((finished_at - trace.started_at).total_seconds() * 1000)
    session.commit()
    session.refresh(trace)
    return trace


def record_dead_letter(
    session: Session,
    *,
    failed_job_id: str,
    failed_queue: str,
    task_name: str | None,
    exc_type: str,
    exc_message: str,
    traceback: str,
    payload: dict[str, Any] | None,
) -> DeadLetterJob:
    existing = session.scalar(
        select(DeadLetterJob).where(DeadLetterJob.failed_job_id == failed_job_id)
    )
    if existing is not None:
        existing.failed_queue = failed_queue
        existing.task_name = task_name
        existing.status = "open"
        existing.exc_type = exc_type
        existing.exc_message = exc_message[:4000]
        existing.traceback = traceback
        existing.payload_json = payload
        dead_letter = existing
    else:
        dead_letter = DeadLetterJob(
            failed_job_id=failed_job_id,
            failed_queue=failed_queue,
            task_name=task_name,
            status="open",
            exc_type=exc_type,
            exc_message=exc_message[:4000],
            traceback=traceback,
            payload_json=payload,
        )
        session.add(dead_letter)
    session.commit()
    session.refresh(dead_letter)
    return dead_letter


def list_traces(
    session: Session,
    *,
    status: str | None = None,
    task_name: str | None = None,
    limit: int = 20,
) -> list[PipelineTrace]:
    stmt = select(PipelineTrace).order_by(PipelineTrace.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(PipelineTrace.status == status)
    if task_name:
        stmt = stmt.where(PipelineTrace.task_name == task_name)
    return list(session.scalars(stmt))


def list_dead_letters(
    session: Session, *, status: str | None = None, limit: int = 20
) -> list[DeadLetterJob]:
    stmt = select(DeadLetterJob).order_by(DeadLetterJob.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(DeadLetterJob.status == status)
    return list(session.scalars(stmt))


def mark_dead_letter_ignored(session: Session, *, dead_letter_id: int) -> DeadLetterJob:
    dead_letter = session.get(DeadLetterJob, dead_letter_id)
    if dead_letter is None:
        raise ValueError(f"dead letter not found: {dead_letter_id}")
    dead_letter.status = "ignored"
    session.commit()
    session.refresh(dead_letter)
    return dead_letter


def mark_dead_letter_replayed(
    session: Session, *, dead_letter_id: int, replayed_job_id: str
) -> DeadLetterJob:
    dead_letter = session.get(DeadLetterJob, dead_letter_id)
    if dead_letter is None:
        raise ValueError(f"dead letter not found: {dead_letter_id}")
    dead_letter.status = "replayed"
    dead_letter.replayed_job_id = replayed_job_id
    dead_letter.replayed_at = _now()
    session.commit()
    session.refresh(dead_letter)
    return dead_letter


def trace_status_counts(session: Session) -> list[dict[str, object]]:
    rows = session.execute(
        select(PipelineTrace.status, func.count())
        .group_by(PipelineTrace.status)
        .order_by(func.count().desc())
    )
    return [{"status": status, "count": int(count)} for status, count in rows]


def trace_task_counts(session: Session) -> list[dict[str, object]]:
    rows = session.execute(
        select(PipelineTrace.task_name, PipelineTrace.status, func.count())
        .group_by(PipelineTrace.task_name, PipelineTrace.status)
        .order_by(PipelineTrace.task_name, PipelineTrace.status)
    )
    return [
        {"task_name": task_name, "status": status, "count": int(count)}
        for task_name, status, count in rows
    ]


def dead_letter_status_counts(session: Session) -> list[dict[str, object]]:
    rows = session.execute(
        select(DeadLetterJob.status, func.count())
        .group_by(DeadLetterJob.status)
        .order_by(func.count().desc())
    )
    return [{"status": status, "count": int(count)} for status, count in rows]


def run_with_trace(
    *,
    session_factory: Callable[[], Session],
    context: TraceContext,
    func: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    with session_factory() as session:
        trace = begin_trace(session, context)
    try:
        result = func()
    except Exception as exc:
        with session_factory() as session:
            persisted = session.get(PipelineTrace, trace.id)
            if persisted is not None:
                fail_trace(session, persisted, exc)
        raise
    with session_factory() as session:
        persisted = session.get(PipelineTrace, trace.id)
        if persisted is not None:
            finish_trace(session, persisted, result)
    return result
