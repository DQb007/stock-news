from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.config import get_settings
from stock_news.content import hash_text
from stock_news.freshness import evaluate_raw_item_freshness, freshness_rejection_reason
from stock_news.models import NormalizedEvent, RawItem, WatchlistSymbol

MIN_NORMALIZE_CONTENT_SCORE = 60


@dataclass(frozen=True)
class NormalizeResult:
    raw_item_id: int
    normalized_event_id: int | None
    status: str
    reason: str


def normalize_result_to_dict(result: NormalizeResult) -> dict[str, object]:
    return {
        "raw_item_id": result.raw_item_id,
        "normalized_event_id": result.normalized_event_id,
        "status": result.status,
        "reason": result.reason,
    }


def normalized_event_to_dict(event: NormalizedEvent) -> dict[str, object]:
    return {
        "id": event.id,
        "raw_item_id": event.raw_item_id,
        "ticker": event.ticker,
        "company_name": event.company_name,
        "normalized_title": event.normalized_title,
        "language": event.language,
        "event_url": event.event_url,
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "dedupe_key": event.dedupe_key,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def _text_for_matching(raw_item: RawItem) -> str:
    return " ".join(
        part
        for part in [raw_item.raw_title, raw_item.raw_summary, raw_item.raw_body]
        if part
    ).lower()


def _symbol_tokens(symbol: WatchlistSymbol) -> list[str]:
    tokens = [symbol.ticker, symbol.company_name]
    if symbol.aliases:
        tokens.extend(str(alias) for alias in symbol.aliases)
    return [token.strip().lower() for token in tokens if token and token.strip()]


def _contains_symbol_token(haystack: str, token: str) -> bool:
    escaped = re.escape(token)
    return re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", haystack, re.IGNORECASE) is not None


def match_watchlist_symbol(
    raw_item: RawItem, symbols: list[WatchlistSymbol]
) -> WatchlistSymbol | None:
    haystack = _text_for_matching(raw_item)
    title = raw_item.raw_title or ""
    symbols_by_ticker = {symbol.ticker.upper(): symbol for symbol in symbols}
    prefix_match = re.match(r"^\s*([A-Z][A-Z0-9.\-]{0,31})\b", title)
    if prefix_match:
        prefixed_symbol = symbols_by_ticker.get(prefix_match.group(1).upper())
        if prefixed_symbol is not None:
            return prefixed_symbol

    for symbol in symbols:
        if any(_contains_symbol_token(haystack, token) for token in _symbol_tokens(symbol)):
            return symbol
    return None


def _event_time(raw_item: RawItem) -> datetime:
    return raw_item.published_at or raw_item.fetched_at


def _dedupe_key(raw_item: RawItem, symbol: WatchlistSymbol) -> str:
    event_url = raw_item.canonical_url or raw_item.url
    basis = f"{symbol.ticker}|{event_url}|{raw_item.raw_title}"
    return hash_text(basis)[:128]


def normalize_raw_item(session: Session, *, raw_item_id: int) -> NormalizeResult:
    raw_item = session.get(RawItem, raw_item_id)
    if raw_item is None:
        raise ValueError(f"raw item not found: {raw_item_id}")

    if raw_item.content_fetch_status != "enriched":
        return NormalizeResult(raw_item.id, None, "skipped", "raw item is not enriched")

    freshness = evaluate_raw_item_freshness(
        raw_item,
        max_age_hours=get_settings().news_max_age_hours,
    )
    if not freshness.is_fresh:
        return NormalizeResult(
            raw_item.id,
            None,
            "skipped",
            freshness_rejection_reason(freshness),
        )

    if (raw_item.content_quality_score or 0) < MIN_NORMALIZE_CONTENT_SCORE:
        return NormalizeResult(raw_item.id, None, "skipped", "content quality below threshold")

    symbols = list(
        session.scalars(
            select(WatchlistSymbol).where(WatchlistSymbol.enabled.is_(True)).order_by(WatchlistSymbol.ticker)
        )
    )
    symbol = match_watchlist_symbol(raw_item, symbols)
    if symbol is None:
        return NormalizeResult(raw_item.id, None, "skipped", "no enabled watchlist symbol matched")

    dedupe_key = _dedupe_key(raw_item, symbol)
    existing = session.scalar(
        select(NormalizedEvent).where(NormalizedEvent.dedupe_key == dedupe_key)
    )
    if existing is not None:
        return NormalizeResult(raw_item.id, existing.id, "skipped", "duplicate normalized event")

    event = NormalizedEvent(
        raw_item_id=raw_item.id,
        ticker=symbol.ticker,
        company_name=symbol.company_name,
        normalized_title=raw_item.raw_title.strip(),
        summary=raw_item.raw_summary,
        language="en",
        event_url=raw_item.canonical_url or raw_item.url,
        event_time=_event_time(raw_item),
        dedupe_key=dedupe_key,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return NormalizeResult(raw_item.id, event.id, "created", "normalized event created")


def normalize_pending_raw_items(session: Session, *, limit: int = 20) -> list[NormalizeResult]:
    raw_items = list(
        session.scalars(
            select(RawItem)
            .where(RawItem.content_fetch_status == "enriched")
            .where(RawItem.content_quality_score >= MIN_NORMALIZE_CONTENT_SCORE)
            .order_by(RawItem.fetched_at)
            .limit(limit)
        )
    )
    return [normalize_raw_item(session, raw_item_id=raw_item.id) for raw_item in raw_items]


def list_normalized_events(
    session: Session, *, ticker: str | None = None, limit: int = 20
) -> list[NormalizedEvent]:
    stmt = select(NormalizedEvent).order_by(NormalizedEvent.created_at.desc()).limit(limit)
    if ticker:
        stmt = stmt.where(NormalizedEvent.ticker == ticker.strip().upper())
    return list(session.scalars(stmt))


def delete_normalized_event(session: Session, *, normalized_event_id: int) -> bool:
    event = session.get(NormalizedEvent, normalized_event_id)
    if event is None:
        return False
    session.delete(event)
    session.commit()
    return True
