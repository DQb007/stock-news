from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from stock_news.config import Settings
from stock_news.models import (
    AIAssessment,
    CandidateEvent,
    EmailDelivery,
    PushDecision,
    RawItem,
)
from stock_news.queues import DEFAULT_QUEUES, redis_connection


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
