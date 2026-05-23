from __future__ import annotations

import pytest

from stock_news.ai import (
    EVENT_TYPE_CN,
    AssessmentOutput,
    HttpAssessmentProvider,
    ai_assessment_to_dict,
    build_heuristic_assessment,
    validate_assessment_output,
)
from stock_news.models import AIAssessment, CandidateEvent, NewsSource, NormalizedEvent, RawItem


def _candidate(
    *,
    trust_level: int = 95,
    content_quality_score: int = 85,
    event_type: str = "MAJOR_CONTRACT_OR_CUSTOMER",
    rule_id: str = "major_contract_or_customer_v1",
    rule_score: int = 85,
    evidence: list[str] | None = None,
) -> CandidateEvent:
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
        event_type=event_type,
        rule_id=rule_id,
        rule_score=rule_score,
        evidence_json={
            "matches": evidence
            or ["major multi-year contract", "large enterprise customer"]
        },
    )


def test_heuristic_assessment_outputs_valid_chinese_fields() -> None:
    output = build_heuristic_assessment(_candidate())

    validate_assessment_output(output)

    assert output.bullish_score == 92
    assert output.confidence_score == 97
    assert output.cn_title == "SAMP 重大合同或关键客户"
    assert "重大合同或关键客户" in output.cn_summary
    assert "Major Multi-Year Contract" not in output.cn_summary
    assert "large enterprise customer" not in output.cn_bullish_reason
    assert output.risk_flags == []


def test_heuristic_assessment_supports_nasdaq100_event_type() -> None:
    output = build_heuristic_assessment(
        _candidate(
            event_type="NASDAQ100_INDEX_INCLUSION",
            rule_id="nasdaq100_index_inclusion_v1",
            rule_score=95,
            evidence=["added to the nasdaq-100"],
        )
    )

    assert output.cn_title == "SAMP 纳斯达克100指数纳入"
    assert EVENT_TYPE_CN["NASDAQ100_INDEX_INCLUSION"] in output.cn_summary
    assert output.bullish_score == 100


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


def test_http_assessment_provider_parses_structured_json(monkeypatch) -> None:
    class _Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"bullish_score": 96, "confidence_score": 91, '
                                '"event_type": "MAJOR_CONTRACT_OR_CUSTOMER", '
                                '"impact_horizon": "short_term", "risk_flags": [], '
                                '"cn_title": "SAMP 重大合同", "cn_summary": "摘要", '
                                '"cn_bullish_reason": "理由", "cn_risk_note": "风险", '
                                '"evidence_summary": "证据"}'
                            )
                        }
                    }
                ]
            }

    monkeypatch.setattr("stock_news.ai.httpx.post", lambda *_args, **_kwargs: _Response())

    output = HttpAssessmentProvider(
        base_url="https://ai.example.com/",
        model="gpt-test",
        api_key="secret",
    ).assess(_candidate())

    assert output.bullish_score == 96
    assert output.confidence_score == 91
    assert output.model_version == "http-gpt-test"


def test_http_assessment_provider_raises_when_http_fails(monkeypatch) -> None:
    def _raise(*_args, **_kwargs):
        raise RuntimeError("network failed")

    monkeypatch.setattr("stock_news.ai.httpx.post", _raise)

    with pytest.raises(RuntimeError, match="network failed"):
        HttpAssessmentProvider(
            base_url="https://ai.example.com/",
            model="gpt-test",
            api_key="secret",
        ).assess(_candidate())


def test_heuristic_assessment_dict_rebuilds_legacy_english_text() -> None:
    candidate = _candidate()
    assessment = AIAssessment(
        id=13,
        candidate_event=candidate,
        candidate_event_id=16,
        bullish_score=100,
        confidence_score=100,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        impact_horizon="short_term",
        risk_flags_json=["source_trust_medium_or_low"],
        cn_title="SAMP 重大合同或关键客户",
        cn_summary=(
            "SAMP Press release shows major multi-year contract "
            "with large enterprise customer."
        ),
        cn_bullish_reason="关键证据包括：major multi-year contract; large enterprise customer.",
        cn_risk_note="No material risk.",
        evidence_summary="source company-ir evidence major contract",
        model_version="heuristic-local-v1",
        prompt_version="heuristic-cn-v1",
    )

    payload = ai_assessment_to_dict(assessment)

    assert payload["event_type_label"] == "重大合同或关键客户"
    assert payload["impact_horizon_label"] == "短期"
    assert payload["risk_flags_labels"] == ["来源可信度偏低"]
    assert "major multi-year contract" not in str(payload["cn_summary"])
    assert "large enterprise customer" not in str(payload["cn_bullish_reason"])
