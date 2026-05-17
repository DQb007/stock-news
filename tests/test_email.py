from __future__ import annotations

from stock_news.email import build_email_body
from stock_news.models import (
    AIAssessment,
    CandidateEvent,
    NewsSource,
    NormalizedEvent,
    PushDecision,
    RawItem,
)


def test_email_body_keeps_explanatory_content_chinese() -> None:
    source = NewsSource(name="company-ir", source_type="company_ir", trust_level=95)
    raw_item = RawItem(
        raw_title="Sample Company Wins Major Multi-Year Contract",
        content_quality_score=85,
        source=source,
    )
    event = NormalizedEvent(
        ticker="SAMP",
        company_name="Sample Company",
        normalized_title=raw_item.raw_title,
        event_url="https://example.com/company-ir/sample",
        raw_item=raw_item,
    )
    candidate = CandidateEvent(
        normalized_event=event,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        rule_id="major_contract_or_customer_v1",
        rule_score=85,
        evidence_json={"matches": ["major multi-year contract"]},
    )
    assessment = AIAssessment(
        candidate_event=candidate,
        bullish_score=94,
        confidence_score=99,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        cn_title="SAMP 重大合同或关键客户",
        cn_summary="中文摘要",
        cn_bullish_reason="中文理由",
        cn_risk_note="当前候选事件未发现明显传闻。",
        evidence_summary="中文证据",
        model_version="heuristic-local-v1",
        prompt_version="heuristic-cn-v1",
    )
    decision = PushDecision(
        ai_assessment=assessment,
        should_push=True,
        decision_reason="达到超级利好推送阈值",
        threshold_snapshot_json={},
    )

    body = build_email_body(decision)

    assert "事件类型：重大合同或关键客户" in body
    assert "系统命中 1 条关键证据" in body
    assert "major multi-year contract" not in body
    assert "规则：" not in body
    assert "模型版本" not in body
