from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.config import get_settings
from stock_news.freshness import evaluate_raw_item_freshness, freshness_rejection_reason
from stock_news.models import AIAssessment, CandidateEvent, NormalizedEvent, PushDecision, RawItem

MIN_BULLISH_SCORE = 90
MIN_CONFIDENCE_SCORE = 85
MIN_SOURCE_TRUST = 85
MIN_CONTENT_QUALITY = 70
BLOCKING_RISK_FLAGS = {
    "rumor_or_unconfirmed",
    "sponsored_or_paid_content",
    "non_binding_agreement",
    "source_trust_medium_or_low",
    "content_quality_moderate",
}


@dataclass(frozen=True)
class DecisionResult:
    ai_assessment_id: int
    push_decision_id: int
    status: str
    should_push: bool
    reason: str


def decision_result_to_dict(result: DecisionResult) -> dict[str, object]:
    return {
        "ai_assessment_id": result.ai_assessment_id,
        "push_decision_id": result.push_decision_id,
        "status": result.status,
        "should_push": result.should_push,
        "reason": result.reason,
    }


def push_decision_to_dict(decision: PushDecision) -> dict[str, object]:
    assessment = decision.ai_assessment
    candidate = assessment.candidate_event
    event = candidate.normalized_event
    return {
        "id": decision.id,
        "ai_assessment_id": decision.ai_assessment_id,
        "should_push": decision.should_push,
        "decision_reason": decision.decision_reason,
        "threshold_snapshot_json": decision.threshold_snapshot_json,
        "ticker": event.ticker,
        "event_type": assessment.event_type,
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "bullish_score": assessment.bullish_score,
        "confidence_score": assessment.confidence_score,
        "decided_at": decision.decided_at.isoformat() if decision.decided_at else None,
    }


def _threshold_snapshot() -> dict[str, object]:
    settings = get_settings()
    return {
        "min_bullish_score": MIN_BULLISH_SCORE,
        "min_confidence_score": MIN_CONFIDENCE_SCORE,
        "min_source_trust": MIN_SOURCE_TRUST,
        "min_content_quality": MIN_CONTENT_QUALITY,
        "news_max_age_hours": settings.news_max_age_hours,
        "blocking_risk_flags": sorted(BLOCKING_RISK_FLAGS),
    }


def _raw_item(assessment: AIAssessment) -> RawItem:
    return assessment.candidate_event.normalized_event.raw_item


def _normalized_event(assessment: AIAssessment) -> NormalizedEvent:
    return assessment.candidate_event.normalized_event


def _risk_flags(assessment: AIAssessment) -> set[str]:
    raw_flags = assessment.risk_flags_json or []
    if not isinstance(raw_flags, list):
        return {"invalid_risk_flags"}
    return {str(flag).strip() for flag in raw_flags if str(flag).strip()}


def _has_prior_push_for_same_event(session: Session, assessment: AIAssessment) -> bool:
    event = _normalized_event(assessment)
    stmt = (
        select(PushDecision.id)
        .join(PushDecision.ai_assessment)
        .join(AIAssessment.candidate_event)
        .join(CandidateEvent.normalized_event)
        .where(PushDecision.should_push.is_(True))
        .where(AIAssessment.event_type == assessment.event_type)
        .where(NormalizedEvent.ticker == event.ticker)
        .where(NormalizedEvent.event_time == event.event_time)
        .where(AIAssessment.id != assessment.id)
        .limit(1)
    )
    return session.scalar(stmt) is not None


def _decision_reason(session: Session, assessment: AIAssessment) -> tuple[bool, str]:
    raw_item = _raw_item(assessment)
    source = raw_item.source
    risk_flags = _risk_flags(assessment)
    blocking_flags = sorted(risk_flags.intersection(BLOCKING_RISK_FLAGS))
    freshness = evaluate_raw_item_freshness(
        raw_item,
        max_age_hours=get_settings().news_max_age_hours,
    )

    if assessment.bullish_score < MIN_BULLISH_SCORE:
        return False, f"利好强度不足：{assessment.bullish_score} < {MIN_BULLISH_SCORE}"
    if assessment.confidence_score < MIN_CONFIDENCE_SCORE:
        return False, f"可信度不足：{assessment.confidence_score} < {MIN_CONFIDENCE_SCORE}"
    if source.trust_level < MIN_SOURCE_TRUST:
        return False, f"来源可信等级不足：{source.trust_level} < {MIN_SOURCE_TRUST}"
    if (raw_item.content_quality_score or 0) < MIN_CONTENT_QUALITY:
        return False, (
            f"正文质量不足：{raw_item.content_quality_score or 0} < {MIN_CONTENT_QUALITY}"
        )
    if not freshness.is_fresh:
        return False, freshness_rejection_reason(freshness)
    if blocking_flags:
        return False, f"存在阻断风险标记：{'、'.join(blocking_flags)}"
    if _has_prior_push_for_same_event(session, assessment):
        return False, "同一 ticker、事件类型和事件时间已存在通过推送的决策"
    return True, "达到超级利好推送阈值"


def decide_ai_assessment(session: Session, *, ai_assessment_id: int) -> DecisionResult:
    assessment = session.get(AIAssessment, ai_assessment_id)
    if assessment is None:
        raise ValueError(f"AI assessment not found: {ai_assessment_id}")

    existing = assessment.push_decision
    if existing is not None:
        return DecisionResult(
            ai_assessment_id=assessment.id,
            push_decision_id=existing.id,
            status="skipped",
            should_push=existing.should_push,
            reason="decision already exists",
        )

    should_push, reason = _decision_reason(session, assessment)
    decision = PushDecision(
        ai_assessment_id=assessment.id,
        should_push=should_push,
        decision_reason=reason,
        threshold_snapshot_json=_threshold_snapshot(),
    )
    session.add(decision)
    session.commit()
    session.refresh(decision)
    return DecisionResult(
        ai_assessment_id=assessment.id,
        push_decision_id=decision.id,
        status="created",
        should_push=decision.should_push,
        reason=decision.decision_reason,
    )


def decide_pending_ai_assessments(
    session: Session, *, limit: int = 20
) -> list[DecisionResult]:
    decided_subquery = select(PushDecision.ai_assessment_id)
    assessments = list(
        session.scalars(
            select(AIAssessment)
            .where(AIAssessment.id.not_in(decided_subquery))
            .order_by(AIAssessment.created_at)
            .limit(limit)
        )
    )
    return [
        decide_ai_assessment(session, ai_assessment_id=assessment.id)
        for assessment in assessments
    ]


def list_push_decisions(
    session: Session, *, should_push: bool | None = None, limit: int = 20
) -> list[PushDecision]:
    stmt = select(PushDecision).order_by(PushDecision.decided_at.desc()).limit(limit)
    if should_push is not None:
        stmt = stmt.where(PushDecision.should_push.is_(should_push))
    return list(session.scalars(stmt))
