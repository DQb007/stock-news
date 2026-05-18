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
        config_json={
            "description": "SEC EDGAR filings. Highest trust official source.",
            "company_ciks": [
                {"ticker": "AAPL", "cik": "0000320193"},
                {"ticker": "MSFT", "cik": "0000789019"},
                {"ticker": "GOOGL", "cik": "0001652044"},
                {"ticker": "AMZN", "cik": "0001018724"},
                {"ticker": "NVDA", "cik": "0001045810"},
                {"ticker": "META", "cik": "0001326801"},
                {"ticker": "TSLA", "cik": "0001318605"},
                {"ticker": "NVS", "cik": "0001114448"},
            ],
        },
    ),
    DefaultNewsSource(
        name="company-ir",
        source_type="company_ir",
        trust_level=95,
        fetch_interval_seconds=300,
        enabled=True,
        config_json={
            "description": "Company investor relations pages and official press releases.",
            "official_sources": [
                {
                    "ticker": "AAPL",
                    "label": "Apple Newsroom",
                    "feed_url": "https://www.apple.com/newsroom/rss-feed.rss",
                },
                {
                    "ticker": "MSFT",
                    "label": "Microsoft Source",
                    "feed_url": "https://news.microsoft.com/source/feed/",
                },
                {
                    "ticker": "MSFT",
                    "label": "Official Microsoft Blog",
                    "feed_url": "https://blogs.microsoft.com/feed/",
                },
                {
                    "ticker": "GOOGL",
                    "label": "Google Keyword",
                    "feed_url": "https://blog.google/rss/",
                },
                {
                    "ticker": "GOOGL",
                    "label": "Alphabet Blog",
                    "feed_url": "https://blog.google/alphabet/rss/",
                },
                {
                    "ticker": "AMZN",
                    "label": "Amazon News",
                    "feed_url": "https://www.aboutamazon.com/news/rss",
                },
                {
                    "ticker": "NVDA",
                    "label": "NVIDIA Newsroom",
                    "page_url": "https://nvidianews.nvidia.com/news/latest",
                    "link_include_patterns": ["/news/"],
                },
                {
                    "ticker": "META",
                    "label": "Meta Newsroom",
                    "page_url": "https://about.fb.com/news/",
                    "link_include_patterns": ["/news/"],
                },
                {
                    "ticker": "TSLA",
                    "label": "Tesla Blog",
                    "page_url": "https://www.tesla.com/blog",
                    "link_include_patterns": ["/blog/"],
                },
                {
                    "ticker": "NVS",
                    "label": "Novartis News",
                    "page_url": "https://www.novartis.com/news",
                    "link_include_patterns": ["/news/media-releases/"],
                },
            ],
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
