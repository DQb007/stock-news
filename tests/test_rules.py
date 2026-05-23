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


def test_nasdaq100_inclusion_is_super_bullish() -> None:
    event = _event(
        title="Sample Company Will Join the Nasdaq-100 Index",
        body=(
            "Nasdaq announced the company will be added to the Nasdaq-100 Index "
            "before market open next week."
        ),
    )

    matches = match_candidate_rules(event)

    assert [match.event_type for match in matches] == ["NASDAQ100_INDEX_INCLUSION"]
    assert matches[0].rule_score == 95


def test_nasdaq_composite_is_not_treated_as_super_bullish() -> None:
    event = _event(
        title="Sample Company Added to the Nasdaq Composite Index",
        body="The company has been included in the Nasdaq Composite Index.",
    )

    assert match_candidate_rules(event) == []


def test_nasdaq_uplisting_is_regular_positive_not_super_bullish() -> None:
    event = _event(
        title="Sample Company Approved for Listing on the Nasdaq",
        body=(
            "The company announced it has been approved for listing on the Nasdaq "
            "and will commence trading on the Nasdaq Capital Market tomorrow."
        ),
    )

    matches = match_candidate_rules(event)

    assert [match.event_type for match in matches] == ["NASDAQ_UPLISTING_OR_LISTING"]
    assert matches[0].rule_score == 78


def test_nasdaq100_mention_without_addition_does_not_match() -> None:
    event = _event(
        title="Sample Company Outperforms Nasdaq-100 Peers",
        body=(
            "The company said its revenue growth outperformed several Nasdaq-100 peers, "
            "but it did not announce index inclusion."
        ),
    )

    assert match_candidate_rules(event) == []


def test_non_binding_strategic_partnership_is_blocked() -> None:
    event = _event(
        title="Sample Company Announces Strategic Partnership",
        body=(
            "The companies signed a non-binding memorandum of understanding for a "
            "strategic partnership. No definitive commercial agreement was signed."
        ),
    )

    assert match_candidate_rules(event) == []


def test_no_financial_terms_disclosed_blocks_major_contract() -> None:
    event = _event(
        title="Sample Company Announces Major Contract",
        body=(
            "The company announced a major contract with a customer, but no financial "
            "terms disclosed and the scope remains subject to future purchase orders."
        ),
    )

    assert match_candidate_rules(event) == []


def test_paid_content_blocks_fda_positive_language() -> None:
    event = _event(
        title="Sponsored: Sample Pharma FDA Approved Treatment Overview",
        body=(
            "This sponsored paid content discusses an FDA approved treatment category "
            "and is not a company regulatory announcement."
        ),
    )

    assert match_candidate_rules(event) == []
