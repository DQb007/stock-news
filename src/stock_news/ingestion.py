from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import feedparser
from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.content import extract_article_content, hash_text
from stock_news.models import NewsSource, RawItem


@dataclass(frozen=True)
class IngestResult:
    created: int
    skipped: int
    raw_item_ids: list[int]


@dataclass(frozen=True)
class EnrichResult:
    raw_item_id: int
    status: str
    content_quality_score: int | None
    canonical_url: str | None


def ingest_result_to_dict(result: IngestResult) -> dict[str, object]:
    return {
        "created": result.created,
        "skipped": result.skipped,
        "raw_item_ids": result.raw_item_ids,
    }


def enrich_result_to_dict(result: EnrichResult) -> dict[str, object]:
    return {
        "raw_item_id": result.raw_item_id,
        "status": result.status,
        "content_quality_score": result.content_quality_score,
        "canonical_url": result.canonical_url,
    }


def raw_item_to_dict(raw_item: RawItem) -> dict[str, object]:
    return {
        "id": raw_item.id,
        "source_id": raw_item.source_id,
        "source_item_id": raw_item.source_item_id,
        "url": raw_item.url,
        "raw_title": raw_item.raw_title,
        "published_at": raw_item.published_at.isoformat() if raw_item.published_at else None,
        "fetched_at": raw_item.fetched_at.isoformat() if raw_item.fetched_at else None,
        "content_fetch_status": raw_item.content_fetch_status,
        "content_quality_score": raw_item.content_quality_score,
        "canonical_url": raw_item.canonical_url,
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


def _rss_source_item_id(entry: object, url: str) -> str:
    candidate = _entry_text(entry, "id") or _entry_text(entry, "guid") or url
    return candidate[:512]


def ingest_rss_feed(
    session: Session,
    *,
    source_name: str,
    feed_url: str,
    limit: int | None = None,
) -> IngestResult:
    source = session.scalar(select(NewsSource).where(NewsSource.name == source_name))
    if source is None:
        raise ValueError(f"news source not found: {source_name}")
    if source.source_type != "rss":
        raise ValueError(f"news source is not rss: {source_name}")

    parsed_feed = feedparser.parse(feed_url)
    created = 0
    skipped = 0
    raw_item_ids: list[int] = []

    entries = parsed_feed.entries[:limit] if limit else parsed_feed.entries
    for entry in entries:
        url = _entry_text(entry, "link")
        title = _entry_text(entry, "title")
        summary = _entry_text(entry, "summary")
        if not url or not title:
            skipped += 1
            continue

        source_item_id = _rss_source_item_id(entry, url)
        fingerprint = hash_text(f"{source.name}|{source_item_id}|{url}|{title}|{summary}")
        existing = session.scalar(select(RawItem).where(RawItem.content_hash == fingerprint))
        if existing is not None:
            skipped += 1
            raw_item_ids.append(existing.id)
            continue

        raw_item = RawItem(
            source_id=source.id,
            source_item_id=source_item_id,
            url=url,
            raw_title=title,
            raw_summary=summary or None,
            raw_body=None,
            published_at=_entry_published_at(entry),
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
    return IngestResult(created=created, skipped=skipped, raw_item_ids=raw_item_ids)


def enrich_raw_item(session: Session, *, raw_item_id: int) -> EnrichResult:
    raw_item = session.get(RawItem, raw_item_id)
    if raw_item is None:
        raise ValueError(f"raw item not found: {raw_item_id}")

    extracted = extract_article_content(raw_item.url)
    raw_item.raw_body = extracted.body
    raw_item.canonical_url = extracted.canonical_url
    raw_item.content_quality_score = extracted.content_quality_score
    raw_item.content_fetch_status = extracted.status
    session.commit()
    session.refresh(raw_item)
    return EnrichResult(
        raw_item_id=raw_item.id,
        status=raw_item.content_fetch_status,
        content_quality_score=raw_item.content_quality_score,
        canonical_url=raw_item.canonical_url,
    )


def enrich_pending_raw_items(session: Session, *, limit: int = 20) -> list[EnrichResult]:
    raw_items = list(
        session.scalars(
            select(RawItem)
            .where(RawItem.content_fetch_status.in_(["discovered", "article_fetch_failed"]))
            .order_by(RawItem.fetched_at)
            .limit(limit)
        )
    )
    return [enrich_raw_item(session, raw_item_id=raw_item.id) for raw_item in raw_items]


def list_raw_items(
    session: Session, *, status: str | None = None, limit: int = 20
) -> list[RawItem]:
    stmt = select(RawItem).order_by(RawItem.fetched_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(RawItem.content_fetch_status == status)
    return list(session.scalars(stmt))


def delete_raw_item(session: Session, *, raw_item_id: int) -> bool:
    raw_item = session.get(RawItem, raw_item_id)
    if raw_item is None:
        return False
    session.delete(raw_item)
    session.commit()
    return True
