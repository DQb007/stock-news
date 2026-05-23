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
                    "ticker": "AMD",
                    "label": "AMD Newsroom",
                    "page_url": "https://www.amd.com/en/newsroom.html",
                    "link_include_patterns": ["/en/newsroom/press-releases/"],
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
                    "ticker": "ARM",
                    "label": "Arm Newsroom",
                    "page_url": "https://newsroom.arm.com/news",
                    "link_include_patterns": ["/news/"],
                },
                {
                    "ticker": "ASML",
                    "label": "ASML Press Releases",
                    "page_url": "https://www.asml.com/en/en/news/press-releases",
                    "link_include_patterns": ["/news/press-releases/"],
                },
                {
                    "ticker": "AVGO",
                    "label": "Broadcom Investor News",
                    "page_url": "https://investors.broadcom.com/",
                    "link_include_patterns": ["/news-releases/news-release-details/"],
                },
                {
                    "ticker": "BABA",
                    "label": "Alibaba Group Press Releases",
                    "page_url": "https://www.alibabagroup.com/en-US/news-press-releases",
                    "link_include_patterns": ["/en-US/document-"],
                },
                {
                    "ticker": "ADBE",
                    "label": "Adobe Newsroom",
                    "page_url": "https://news.adobe.com/",
                    "link_include_patterns": ["/news/"],
                    "link_exclude_patterns": ["/tag/", "/author/", "/page/"],
                },
                {
                    "ticker": "DELL",
                    "label": "Dell Technologies Press Releases",
                    "page_url": "https://www.dell.com/en-us/dt/corporate/newsroom.htm",
                    "link_include_patterns": ["detailpage.press-releases"],
                },
                {
                    "ticker": "INTC",
                    "label": "Intel News Releases",
                    "page_url": "https://newsroom.intel.com/index.php",
                    "link_include_patterns": ["/newsroom/"],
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
                {
                    "ticker": "ORCL",
                    "label": "Oracle News",
                    "page_url": "https://www.oracle.com/news/",
                    "link_include_patterns": ["/news/announcement/"],
                },
                {
                    "ticker": "QCOM",
                    "label": "Qualcomm News Releases",
                    "page_url": "https://www.qualcomm.com/news/releases",
                    "link_include_patterns": ["/news/releases/"],
                },
                {
                    "ticker": "MU",
                    "label": "Micron Investor News",
                    "page_url": "https://investors.micron.com/",
                    "link_include_patterns": ["/news-releases/news-release-details/"],
                },
                {
                    "ticker": "MRVL",
                    "label": "Marvell Press Releases",
                    "page_url": "https://www.marvell.com/company/newsroom/press-releases.html",
                    "link_include_patterns": ["/company/newsroom/"],
                },
                {
                    "ticker": "LRCX",
                    "label": "Lam Research Investor News",
                    "page_url": "https://investor.lamresearch.com/",
                    "link_include_patterns": ["Lam-Research-"],
                    "link_exclude_patterns": ["?asPDF"],
                },
                {
                    "ticker": "VRT",
                    "label": "Vertiv News Releases",
                    "page_url": "https://www.vertiv.com/en-us/about/news-and-events/home/",
                    "link_include_patterns": ["/corporate-news/"],
                },
                {
                    "ticker": "STX",
                    "label": "Seagate Press Resources",
                    "page_url": "https://www.seagate.com/stories/press-resources/",
                    "link_include_patterns": ["/stories/"],
                },
                {
                    "ticker": "WDC",
                    "label": "Western Digital Press Releases",
                    "page_url": "https://www.westerndigital.com/company/newsroom/press-releases",
                    "link_include_patterns": ["/company/newsroom/press-releases/"],
                },
                {
                    "ticker": "SNDK",
                    "label": "Sandisk Press Releases",
                    "page_url": "https://www.sandisk.com/company/newsroom",
                    "link_include_patterns": ["/company/newsroom/"],
                    "link_exclude_patterns": ["/404", "/videos/", "/events/"],
                },
                {
                    "ticker": "NOK",
                    "label": "Nokia Newsroom",
                    "page_url": "https://www.nokia.com/newsroom/",
                    "link_include_patterns": ["/newsroom/"],
                    "link_exclude_patterns": ["?h=1&t=", "/en-us/?h=1&t="],
                },
                {
                    "ticker": "TSM",
                    "label": "TSMC Press Center",
                    "page_url": "https://www.tsmc.com/english/news-events/press-releases",
                    "link_include_patterns": ["/english/news-events/press-releases/"],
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
