from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.models import CandidateEvent, NormalizedEvent, RawItem


@dataclass(frozen=True)
class RuleMatch:
    event_type: str
    rule_id: str
    rule_score: int
    evidence: list[str]


@dataclass(frozen=True)
class CandidateFilterResult:
    normalized_event_id: int
    created: int
    skipped: int
    candidate_event_ids: list[int]


RULE_PATTERNS: list[tuple[str, str, int, list[str]]] = [
    (
        "NASDAQ100_INDEX_INCLUSION",
        "nasdaq100_index_inclusion_v1",
        95,
        [
            r"\badded to the nasdaq-100\b",
            r"\bjoining the nasdaq-100\b",
            r"\bincluded in the nasdaq-100\b",
            r"\bwill join the nasdaq-100\b",
            r"\bwill be added to the nasdaq-100\b",
        ],
    ),
    (
        "FDA_APPROVAL_OR_BREAKTHROUGH",
        "fda_approval_or_breakthrough_v1",
        95,
        [
            r"\bfda\b.*\bapproved\b",
            r"\bapproved\b.*\bfda\b",
            r"\bbreakthrough therapy\b",
            r"\bphase 3\b.*\bmet\b.*\bprimary endpoint\b",
            r"\bphase iii\b.*\bmet\b.*\bprimary endpoint\b",
            r"\bphase 3\b.*\bdemonstrat(e|es|ed|ing)\b.*\bclinical benefit\b",
            r"\bphase iii\b.*\bdemonstrat(e|es|ed|ing)\b.*\bclinical benefit\b",
            r"\bsnda\b.*\bfiled\b",
            r"\bregulatory submissions\b.*\b(expected|filed|submitted)\b",
        ],
    ),
    (
        "EARNINGS_BEAT_AND_RAISE",
        "earnings_beat_and_raise_v1",
        90,
        [
            r"\bbeat\b.*\braise[ds]?\b.*\bguidance\b",
            r"\bbetter than expected\b.*\braise[ds]?\b.*\boutlook\b",
            r"\braise[ds]?\b.*\bfull-year guidance\b",
        ],
    ),
    (
        "MAJOR_CONTRACT_OR_CUSTOMER",
        "major_contract_or_customer_v1",
        85,
        [
            r"\bmajor\b.*\bcontract\b",
            r"\bmulti-year\b.*\bcontract\b",
            r"\bawarded\b.*\bcontract\b",
            r"\blarge enterprise customer\b",
            r"\bcommitted minimum purchases\b",
        ],
    ),
    (
        "ACQUISITION_OR_BUYOUT_PREMIUM",
        "acquisition_or_buyout_premium_v1",
        95,
        [
            r"\bacquire[sd]?\b.*\bpremium\b",
            r"\bbuyout\b.*\bpremium\b",
            r"\btake-private\b",
            r"\bmerger agreement\b.*\bpremium\b",
        ],
    ),
    (
        "LARGE_BUYBACK_OR_DIVIDEND",
        "large_buyback_or_dividend_v1",
        80,
        [
            r"\bshare repurchase\b",
            r"\bbuyback\b",
            r"\bspecial dividend\b",
        ],
    ),
    (
        "STRATEGIC_PARTNERSHIP",
        "strategic_partnership_v1",
        75,
        [
            r"\bstrategic partnership\b",
            r"\bpartner(ship)?\b.*\bmajor\b",
            r"\bexclusive partnership\b",
        ],
    ),
    (
        "LEGAL_OR_REGULATORY_WIN",
        "legal_or_regulatory_win_v1",
        80,
        [
            r"\blawsuit\b.*\bwin[sn]?\b",
            r"\bcourt\b.*\brules\b.*\bin favor\b",
            r"\bregulatory clearance\b",
            r"\blicense approval\b",
        ],
    ),
    (
        "NASDAQ_UPLISTING_OR_LISTING",
        "nasdaq_uplisting_or_listing_v1",
        78,
        [
            r"\buplisted to the nasdaq\b",
            r"\bcommence trading on the nasdaq\b",
            r"\bbegan trading on the nasdaq\b",
            r"\bapproved for listing on the nasdaq\b",
            r"\bapproved to list on the nasdaq\b",
            r"\btransfer to the nasdaq\b",
        ],
    ),
]


NEGATIVE_OR_WEAK_PATTERNS = [
    r"\brumou?r\b",
    r"\bunconfirmed\b",
    r"\bsources say\b",
    r"\bsponsored\b",
    r"\bpaid content\b",
    r"\bnon-binding\b",
    r"\bmemorandum of understanding\b",
    r"\bno financial terms disclosed\b",
]

NEGATED_WEAK_SIGNALS = [
    r"\bnot (a )?rumou?r\b",
    r"\bnot sponsored\b",
    r"\bnot paid content\b",
    r"\bnot (a )?non-binding\b",
    r"\bnot (a )?memorandum of understanding\b",
]


def candidate_filter_result_to_dict(result: CandidateFilterResult) -> dict[str, object]:
    return {
        "normalized_event_id": result.normalized_event_id,
        "created": result.created,
        "skipped": result.skipped,
        "candidate_event_ids": result.candidate_event_ids,
    }


def candidate_event_to_dict(candidate: CandidateEvent) -> dict[str, object]:
    return {
        "id": candidate.id,
        "normalized_event_id": candidate.normalized_event_id,
        "event_type": candidate.event_type,
        "rule_id": candidate.rule_id,
        "rule_score": candidate.rule_score,
        "evidence_json": candidate.evidence_json,
        "created_at": candidate.created_at.isoformat() if candidate.created_at else None,
    }


def _event_text(event: NormalizedEvent) -> str:
    raw_item: RawItem = event.raw_item
    return "\n".join(
        part
        for part in [
            event.normalized_title,
            event.summary,
            raw_item.raw_summary,
            raw_item.raw_body,
        ]
        if part
    ).lower()


def _has_negative_or_weak_signal(text: str) -> bool:
    scrubbed = text
    for pattern in NEGATED_WEAK_SIGNALS:
        scrubbed = re.sub(pattern, "", scrubbed, flags=re.IGNORECASE)
    return any(
        re.search(pattern, scrubbed, re.IGNORECASE) for pattern in NEGATIVE_OR_WEAK_PATTERNS
    )


def match_candidate_rules(event: NormalizedEvent) -> list[RuleMatch]:
    text = _event_text(event)
    if _has_negative_or_weak_signal(text):
        return []
    if "nasdaq composite" in text:
        text = text.replace("nasdaq composite", "")

    matches: list[RuleMatch] = []
    for event_type, rule_id, score, patterns in RULE_PATTERNS:
        evidence = []
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                evidence.append(match.group(0))
        if evidence:
            matches.append(
                RuleMatch(
                    event_type=event_type,
                    rule_id=rule_id,
                    rule_score=score,
                    evidence=evidence,
                )
            )
    return matches


def filter_candidate_event(session: Session, *, normalized_event_id: int) -> CandidateFilterResult:
    event = session.get(NormalizedEvent, normalized_event_id)
    if event is None:
        raise ValueError(f"normalized event not found: {normalized_event_id}")

    created = 0
    skipped = 0
    candidate_event_ids: list[int] = []

    for match in match_candidate_rules(event):
        existing = session.scalar(
            select(CandidateEvent).where(
                CandidateEvent.normalized_event_id == event.id,
                CandidateEvent.rule_id == match.rule_id,
            )
        )
        if existing is not None:
            skipped += 1
            candidate_event_ids.append(existing.id)
            continue

        candidate = CandidateEvent(
            normalized_event_id=event.id,
            event_type=match.event_type,
            rule_id=match.rule_id,
            rule_score=match.rule_score,
            evidence_json={"matches": match.evidence},
        )
        session.add(candidate)
        session.flush()
        created += 1
        candidate_event_ids.append(candidate.id)

    session.commit()
    return CandidateFilterResult(
        normalized_event_id=event.id,
        created=created,
        skipped=skipped,
        candidate_event_ids=candidate_event_ids,
    )


def filter_pending_normalized_events(
    session: Session, *, limit: int = 20
) -> list[CandidateFilterResult]:
    events = list(
        session.scalars(select(NormalizedEvent).order_by(NormalizedEvent.created_at).limit(limit))
    )
    return [filter_candidate_event(session, normalized_event_id=event.id) for event in events]


def list_candidate_events(
    session: Session, *, event_type: str | None = None, limit: int = 20
) -> list[CandidateEvent]:
    stmt = select(CandidateEvent).order_by(CandidateEvent.created_at.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(CandidateEvent.event_type == event_type)
    return list(session.scalars(stmt))
