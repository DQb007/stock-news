from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.models import NewsSource


@dataclass(frozen=True)
class DefaultNewsSource:
    name: str
    source_type: str
    trust_level: int
    fetch_interval_seconds: int
    enabled: bool
    config_json: dict


DEFAULT_NEWS_SOURCES = [
    DefaultNewsSource(
        name="sec-edgar",
        source_type="sec_edgar",
        trust_level=100,
        fetch_interval_seconds=300,
        enabled=True,
        config_json={"description": "SEC EDGAR filings. Highest trust official source."},
    ),
    DefaultNewsSource(
        name="company-ir",
        source_type="company_ir",
        trust_level=95,
        fetch_interval_seconds=300,
        enabled=True,
        config_json={
            "description": "Company investor relations pages and official press releases."
        },
    ),
    DefaultNewsSource(
        name="finance-rss",
        source_type="rss",
        trust_level=60,
        fetch_interval_seconds=300,
        enabled=False,
        config_json={
            "description": "RSS discovery source only. Content must be enriched from original URL."
        },
    ),
]


def seed_default_news_sources(session: Session) -> int:
    changed = 0

    for source in DEFAULT_NEWS_SOURCES:
        existing = session.scalar(select(NewsSource).where(NewsSource.name == source.name))
        if existing is None:
            session.add(
                NewsSource(
                    name=source.name,
                    source_type=source.source_type,
                    trust_level=source.trust_level,
                    fetch_interval_seconds=source.fetch_interval_seconds,
                    enabled=source.enabled,
                    config_json=source.config_json,
                )
            )
            changed += 1
            continue

        fields = {
            "source_type": source.source_type,
            "trust_level": source.trust_level,
            "fetch_interval_seconds": source.fetch_interval_seconds,
            "enabled": source.enabled,
            "config_json": source.config_json,
        }
        for field_name, value in fields.items():
            if getattr(existing, field_name) != value:
                setattr(existing, field_name, value)
                changed += 1

    session.commit()
    return changed
