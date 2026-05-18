from __future__ import annotations

from stock_news.models import NormalizedEvent, RawItem
from stock_news.rules import match_candidate_rules


def _event(*, title: str, body: str) -> NormalizedEvent:
    raw_item = RawItem(raw_title=title, raw_body=body, raw_summary="")
    return NormalizedEvent(normalized_title=title, summary="", raw_item=raw_item)


def test_major_contract_rule_matches_definitive_contract() -> None:
    event = _event(
        title="Sample Company Wins Major Multi-Year Contract",
        body=(
            "Sample Company announced a definitive multi-year contract with a large "
            "enterprise customer. The contract includes committed minimum purchases. "
            "The release confirms this is not a rumor and not sponsored content."
        ),
    )

    matches = match_candidate_rules(event)

    assert [match.event_type for match in matches] == ["MAJOR_CONTRACT_OR_CUSTOMER"]
    assert matches[0].rule_score == 85
    assert "multi-year contract" in matches[0].evidence


def test_weak_signal_blocks_candidate_rules() -> None:
    event = _event(
        title="Sample Company Rumor Mentions Major Contract",
        body="Sources say the company may sign a major contract, but it is unconfirmed.",
    )

    assert match_candidate_rules(event) == []


def test_negated_weak_signal_does_not_block_candidate_rules() -> None:
    event = _event(
        title="Sample Company Wins Major Contract",
        body=(
            "The company announced a major contract with a large enterprise customer. "
            "The announcement states this is not a rumor, not sponsored content, "
            "and not a non-binding memorandum."
        ),
    )

    matches = match_candidate_rules(event)

    assert matches
    assert matches[0].event_type == "MAJOR_CONTRACT_OR_CUSTOMER"


def test_phase_three_clinical_benefit_rule_matches_regulatory_submission() -> None:
    event = _event(
        title="Sample Pharma Shows 58% Lower Risk of PSA Progression",
        body=(
            "The product is the first targeted agent to demonstrate a clinical benefit "
            "for patients in a Phase III trial. The company also said an sNDA filed "
            "in the US, China and Japan has decisions expected in H2 2026."
        ),
    )

    matches = match_candidate_rules(event)

    assert [match.event_type for match in matches] == ["FDA_APPROVAL_OR_BREAKTHROUGH"]
    assert matches[0].rule_score == 95
