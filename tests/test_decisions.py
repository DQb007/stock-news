from __future__ import annotations

from datetime import datetime, timedelta

from stock_news import decisions
from stock_news.freshness import FreshnessResult, evaluate_raw_item_freshness
from stock_news.models import AIAssessment, CandidateEvent, NewsSource, NormalizedEvent, RawItem


def _assessment(
    *,
    bullish_score: int = 94,
    confidence_score: int = 99,
    source_trust: int = 95,
    content_quality: int = 85,
    risk_flags: list[str] | None = None,
    published_at: datetime | None = None,
) -> AIAssessment:
    source = NewsSource(name="company-ir", source_type="company_ir", trust_level=source_trust)
    raw_item = RawItem(
        raw_title="Sample Company Wins Major Multi-Year Contract",
        content_quality_score=content_quality,
        published_at=published_at,
        source=source,
    )
    event = NormalizedEvent(
        ticker="SAMP",
        company_name="Sample Company",
        normalized_title=raw_item.raw_title,
        raw_item=raw_item,
    )
    candidate = CandidateEvent(
        normalized_event=event,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        rule_id="major_contract_or_customer_v1",
        rule_score=85,
        evidence_json={"matches": ["major multi-year contract"]},
    )
    return AIAssessment(
        candidate_event=candidate,
        bullish_score=bullish_score,
        confidence_score=confidence_score,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        risk_flags_json=risk_flags or [],
        cn_title="SAMP 重大合同或关键客户",
        cn_summary="摘要",
        cn_bullish_reason="理由",
        cn_risk_note="风险",
        evidence_summary="证据",
        model_version="heuristic-local-v1",
        prompt_version="heuristic-cn-v1",
    )


def test_decision_reason_accepts_high_quality_official_event(monkeypatch) -> None:
    monkeypatch.setattr(decisions, "_has_prior_push_for_same_event", lambda *_: False)
    monkeypatch.setattr(
        decisions,
        "evaluate_raw_item_freshness",
        lambda *_args, **_kwargs: FreshnessResult(True, 1.0, 24),
    )

    should_push, reason = decisions._decision_reason(object(), _assessment())

    assert should_push is True
    assert reason == "达到超级利好推送阈值"


def test_decision_reason_rejects_low_bullish_score(monkeypatch) -> None:
    monkeypatch.setattr(decisions, "_has_prior_push_for_same_event", lambda *_: False)
    monkeypatch.setattr(
        decisions,
        "evaluate_raw_item_freshness",
        lambda *_args, **_kwargs: FreshnessResult(True, 1.0, 24),
    )

    should_push, reason = decisions._decision_reason(
        object(),
        _assessment(bullish_score=89),
    )

    assert should_push is False
    assert reason == "利好强度不足：89 < 90"


def test_decision_reason_rejects_blocking_risk_flags(monkeypatch) -> None:
    monkeypatch.setattr(decisions, "_has_prior_push_for_same_event", lambda *_: False)
    monkeypatch.setattr(
        decisions,
        "evaluate_raw_item_freshness",
        lambda *_args, **_kwargs: FreshnessResult(True, 1.0, 24),
    )

    should_push, reason = decisions._decision_reason(
        object(),
        _assessment(risk_flags=["source_trust_medium_or_low"]),
    )

    assert should_push is False
    assert reason == "存在阻断风险标记：source_trust_medium_or_low"


def test_decision_reason_rejects_stale_news(monkeypatch) -> None:
    monkeypatch.setattr(decisions, "_has_prior_push_for_same_event", lambda *_: False)
    now = datetime(2026, 5, 18, 12, 0, 0)
    monkeypatch.setattr(
        decisions,
        "evaluate_raw_item_freshness",
        lambda raw_item, *, max_age_hours: evaluate_raw_item_freshness(
            raw_item, max_age_hours=max_age_hours, now=now
        ),
    )

    should_push, reason = decisions._decision_reason(
        object(),
        _assessment(published_at=now - timedelta(hours=30)),
    )

    assert should_push is False
    assert reason == "新闻时效性不足：30.0 小时 > 24 小时"
