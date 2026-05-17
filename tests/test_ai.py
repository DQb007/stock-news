from __future__ import annotations

import pytest

from stock_news.ai import AssessmentOutput, build_heuristic_assessment, validate_assessment_output
from stock_news.models import CandidateEvent, NewsSource, NormalizedEvent, RawItem


def _candidate(*, trust_level: int = 95, content_quality_score: int = 85) -> CandidateEvent:
    source = NewsSource(name="company-ir", source_type="company_ir", trust_level=trust_level)
    raw_item = RawItem(
        raw_title="Sample Company Wins Major Multi-Year Contract",
        raw_body="major multi-year contract with large enterprise customer",
        content_quality_score=content_quality_score,
        canonical_url="https://example.com/news",
        source=source,
    )
    event = NormalizedEvent(
        ticker="SAMP",
        company_name="Sample Company",
        normalized_title=raw_item.raw_title,
        raw_item=raw_item,
    )
    return CandidateEvent(
        normalized_event=event,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        rule_id="major_contract_or_customer_v1",
        rule_score=85,
        evidence_json={"matches": ["major multi-year contract", "large enterprise customer"]},
    )


def test_heuristic_assessment_outputs_valid_chinese_fields() -> None:
    output = build_heuristic_assessment(_candidate())

    validate_assessment_output(output)

    assert output.bullish_score == 92
    assert output.confidence_score == 97
    assert output.cn_title == "SAMP 重大合同或关键客户"
    assert "重大合同或关键客户" in output.cn_summary
    assert output.risk_flags == []


def test_validate_assessment_output_rejects_invalid_score() -> None:
    output = AssessmentOutput(
        bullish_score=101,
        confidence_score=80,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        impact_horizon="short_term",
        risk_flags=[],
        cn_title="标题",
        cn_summary="摘要",
        cn_bullish_reason="理由",
        cn_risk_note="风险",
        evidence_summary="证据",
    )

    with pytest.raises(ValueError, match="bullish_score"):
        validate_assessment_output(output)
