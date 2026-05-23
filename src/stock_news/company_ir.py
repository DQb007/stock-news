from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

import feedparser
from lxml import html
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from stock_news.config import get_settings
from stock_news.content import hash_text, read_url_or_file
from stock_news.models import NewsSource, RawItem, WatchlistSymbol

COMPANY_IR_SOURCE_NAME = "company-ir"
MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


@dataclass(frozen=True)
class CompanyIrResult:
    created: int
    skipped: int
    raw_item_ids: list[int]


@dataclass(frozen=True)
class OfficialSourceConfig:
    ticker: str
    label: str
    feed_url: str | None = None
    page_url: str | None = None
    link_include_patterns: list[str] | None = None
    link_exclude_patterns: list[str] | None = None


@dataclass(frozen=True)
class DiscoveredOfficialItem:
    ticker: str
    label: str
    url: str
    title: str
    summary: str | None
    published_at: datetime | None
    source_item_id: str


def company_ir_result_to_dict(result: CompanyIrResult) -> dict[str, object]:
    return {
        "created": result.created,
        "skipped": result.skipped,
        "raw_item_ids": result.raw_item_ids,
    }


def _entry_text(entry: object, key: str) -> str:
    value = getattr(entry, key, "") or ""
    return str(value).strip()


def _entry_published_at(entry: object) -> datetime | None:
    raw = _entry_text(entry, "published") or _entry_text(entry, "updated")
    if not raw:
        return None
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _parse_date_from_text(text: str) -> datetime | None:
    match = re.search(
        r"\b("
        r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?|tember)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?"
        r")\s+([0-3]?\d),\s+(\d{4})\b",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    month = MONTHS[match.group(1).lower()]
    day = int(match.group(2))
    year = int(match.group(3))
    try:
        return datetime(year, month, day, 12)
    except ValueError:
        return None


def _is_stale(published_at: datetime | None, *, max_age_hours: int) -> bool:
    if published_at is None:
        return False
    now = datetime.now(UTC).replace(tzinfo=None)
    age = now - published_at
    return age > timedelta(hours=max_age_hours)


def _rss_source_item_id(entry: object, url: str) -> str:
    candidate = _entry_text(entry, "id") or _entry_text(entry, "guid") or url
    return candidate[:512]


def _official_sources(config_json: dict | None) -> list[OfficialSourceConfig]:
    raw_sources = (config_json or {}).get("official_sources", [])
    if not isinstance(raw_sources, list):
        return []

    sources: list[OfficialSourceConfig] = []
    for raw_source in raw_sources:
        if not isinstance(raw_source, dict):
            continue
        ticker = str(raw_source.get("ticker", "")).strip().upper()
        label = str(raw_source.get("label", "")).strip() or ticker
        feed_url = str(raw_source.get("feed_url", "")).strip() or None
        page_url = str(raw_source.get("page_url", "")).strip() or None
        raw_patterns = raw_source.get("link_include_patterns", [])
        patterns = (
            [str(pattern).strip() for pattern in raw_patterns if str(pattern).strip()]
            if isinstance(raw_patterns, list)
            else []
        )
        raw_excludes = raw_source.get("link_exclude_patterns", [])
        excludes = (
            [str(pattern).strip() for pattern in raw_excludes if str(pattern).strip()]
            if isinstance(raw_excludes, list)
            else []
        )
        if ticker and (feed_url or page_url):
            sources.append(
                OfficialSourceConfig(
                    ticker=ticker,
                    label=label,
                    feed_url=feed_url,
                    page_url=page_url,
                    link_include_patterns=patterns,
                    link_exclude_patterns=excludes,
                )
            )
    return sources


def _feed_items(source: OfficialSourceConfig, *, limit: int | None) -> list[DiscoveredOfficialItem]:
    if not source.feed_url:
        return []

    parsed_feed = feedparser.parse(source.feed_url)
    entries = parsed_feed.entries[:limit] if limit else parsed_feed.entries
    items: list[DiscoveredOfficialItem] = []
    for entry in entries:
        url = _entry_text(entry, "link")
        title = _entry_text(entry, "title")
        summary = _entry_text(entry, "summary")
        if not url or not title:
            continue
        items.append(
            DiscoveredOfficialItem(
                ticker=source.ticker,
                label=source.label,
                url=url,
                title=title,
                summary=summary or None,
                published_at=_entry_published_at(entry),
                source_item_id=_rss_source_item_id(entry, url),
            )
        )
    return items


def _page_items(source: OfficialSourceConfig, *, limit: int | None) -> list[DiscoveredOfficialItem]:
    if not source.page_url:
        return []

    page_html = read_url_or_file(source.page_url)
    document = html.fromstring(page_html)
    patterns = source.link_include_patterns or []
    exclude_patterns = source.link_exclude_patterns or []
    source_host = urlparse(source.page_url).netloc
    seen_urls: set[str] = set()
    items: list[DiscoveredOfficialItem] = []
    for anchor in document.xpath("//a[@href]"):
        href = str(anchor.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        url = urljoin(source.page_url, href)
        if urlparse(url).netloc != source_host:
            continue
        if patterns and not any(pattern in url for pattern in patterns):
            continue
        if exclude_patterns and any(pattern in url for pattern in exclude_patterns):
            continue
        if url in seen_urls:
            continue

        title = " ".join(anchor.itertext()).strip()
        if len(title) < 8:
            continue
        lowered_title = title.lower()
        if lowered_title in {"read more", "newsroom", "news releases"}:
            continue
        if title.startswith("View PDF"):
            continue
        seen_urls.add(url)
        published_at = _parse_date_from_text(title)
        items.append(
            DiscoveredOfficialItem(
                ticker=source.ticker,
                label=source.label,
                url=url,
                title=title,
                summary=f"{source.label} official page discovery",
                published_at=published_at,
                source_item_id=url[:512],
            )
        )
        if limit and len(items) >= limit:
            break
    return items


def _discover_items(
    source: OfficialSourceConfig, *, limit: int | None
) -> list[DiscoveredOfficialItem]:
    items = _feed_items(source, limit=limit)
    if source.page_url:
        remaining = None if limit is None else max(limit - len(items), 0)
        if remaining is None or remaining > 0:
            try:
                items.extend(_page_items(source, limit=remaining))
            except Exception:  # noqa: BLE001 - one official page should not fail the batch.
                pass
    return items


def _enabled_tickers(session: Session) -> set[str]:
    return set(
        session.scalars(
            select(WatchlistSymbol.ticker).where(WatchlistSymbol.enabled.is_(True))
        )
    )


def ingest_company_ir_sources(session: Session, *, limit: int = 20) -> CompanyIrResult:
    source = session.scalar(select(NewsSource).where(NewsSource.name == COMPANY_IR_SOURCE_NAME))
    if source is None:
        raise ValueError(f"news source not found: {COMPANY_IR_SOURCE_NAME}")
    if source.source_type != "company_ir":
        raise ValueError(f"news source is not company_ir: {COMPANY_IR_SOURCE_NAME}")

    enabled_tickers = _enabled_tickers(session)
    official_sources = [
        official_source
        for official_source in _official_sources(source.config_json)
        if official_source.ticker in enabled_tickers
    ]

    created = 0
    skipped = 0
    raw_item_ids: list[int] = []
    per_source_limit = limit if limit > 0 else None
    max_age_hours = get_settings().news_max_age_hours
    for official_source in official_sources:
        for item in _discover_items(official_source, limit=per_source_limit):
            if _is_stale(item.published_at, max_age_hours=max_age_hours):
                skipped += 1
                continue

            title = f"{item.ticker} {item.title}".strip()
            fingerprint = hash_text(
                f"{source.name}|{item.ticker}|{item.source_item_id}|{item.url}|{title}"
            )
            existing = session.scalar(
                select(RawItem).where(
                    or_(
                        RawItem.content_hash == fingerprint,
                        and_(
                            RawItem.source_id == source.id,
                            RawItem.source_item_id == item.source_item_id,
                        ),
                    )
                )
            )
            if existing is not None:
                if existing.published_at is None and item.published_at is not None:
                    existing.published_at = item.published_at
                    session.flush()
                skipped += 1
                raw_item_ids.append(existing.id)
                continue

            raw_item = RawItem(
                source_id=source.id,
                source_item_id=item.source_item_id,
                url=item.url,
                raw_title=title,
                raw_summary=item.summary,
                raw_body=None,
                published_at=item.published_at,
                fetched_at=datetime.now(UTC).replace(tzinfo=None),
                content_hash=fingerprint,
                content_fetch_status="discovered",
                content_quality_score=0,
                canonical_url=None,
            )
            session.add(raw_item)
            session.flush()
            created += 1
            raw_item_ids.append(raw_item.id)

    session.commit()
    return CompanyIrResult(created=created, skipped=skipped, raw_item_ids=raw_item_ids)
