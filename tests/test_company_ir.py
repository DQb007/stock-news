from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import stock_news.company_ir as company_ir
from stock_news.company_ir import OfficialSourceConfig


def test_official_sources_ignores_invalid_entries() -> None:
    sources = company_ir._official_sources(
        {
            "official_sources": [
                {"ticker": "aapl", "label": "Apple", "feed_url": "https://example.com/rss"},
                {"ticker": "", "feed_url": "https://example.com/rss"},
                "invalid",
            ]
        }
    )

    assert len(sources) == 1
    assert sources[0].ticker == "AAPL"
    assert sources[0].label == "Apple"


def test_feed_items_parse_rss_entries(monkeypatch) -> None:
    entry = SimpleNamespace(
        id="official-1",
        link="https://example.com/news/one",
        title="Major product announcement",
        summary="Official company summary",
        published="Mon, 18 May 2026 01:02:03 GMT",
    )
    monkeypatch.setattr(
        company_ir.feedparser,
        "parse",
        lambda _url: SimpleNamespace(entries=[entry]),
    )

    items = company_ir._feed_items(
        OfficialSourceConfig(
            ticker="AAPL",
            label="Apple Newsroom",
            feed_url="https://example.com/rss",
        ),
        limit=10,
    )

    assert len(items) == 1
    assert items[0].ticker == "AAPL"
    assert items[0].url == "https://example.com/news/one"
    assert items[0].source_item_id == "official-1"
    assert items[0].published_at is not None


def test_page_items_discovers_matching_same_host_links(tmp_path: Path) -> None:
    page = tmp_path / "official.html"
    page.write_text(
        """
        <html>
          <body>
            <a href="/news/major-contract">Major contract announcement</a>
            <a href="https://outside.example/news/ignore">External news item</a>
            <a href="/blog/ignore">Wrong section</a>
          </body>
        </html>
        """,
        encoding="utf-8",
    )

    items = company_ir._page_items(
        OfficialSourceConfig(
            ticker="NVDA",
            label="NVIDIA Newsroom",
            page_url=page.as_uri(),
            link_include_patterns=["/news/"],
        ),
        limit=10,
    )

    assert len(items) == 1
    assert items[0].ticker == "NVDA"
    assert items[0].title == "Major contract announcement"
    assert items[0].url.endswith("/news/major-contract")


def test_page_items_parse_date_from_anchor_text(tmp_path: Path) -> None:
    page = tmp_path / "official.html"
    page.write_text(
        """
        <html>
          <body>
            <a href="/news/media-releases/pluvicto">Press release May 17, 2026 Pluvicto data</a>
          </body>
        </html>
        """,
        encoding="utf-8",
    )

    items = company_ir._page_items(
        OfficialSourceConfig(
            ticker="NVS",
            label="Novartis News",
            page_url=page.as_uri(),
            link_include_patterns=["/news/media-releases/"],
        ),
        limit=10,
    )

    assert items[0].published_at is not None
    assert items[0].published_at.isoformat() == "2026-05-17T12:00:00"


def test_page_items_exclude_navigation_pdf_and_read_more(tmp_path: Path) -> None:
    page = tmp_path / "official.html"
    page.write_text(
        """
        <html>
          <body>
            <a href="/company/newsroom/press-releases/alpha">Read more</a>
            <a href="/company/newsroom/press-releases/beta?asPDF">View PDF Version >></a>
            <a href="/company/newsroom/press-releases/gamma">
              Major AI infrastructure announcement
            </a>
            <a href="/newsroom/?h=1&t=stock exchange releases">Newsroom</a>
          </body>
        </html>
        """,
        encoding="utf-8",
    )

    items = company_ir._page_items(
        OfficialSourceConfig(
            ticker="TEST",
            label="Test Source",
            page_url=page.as_uri(),
            link_include_patterns=["/company/newsroom/press-releases/"],
            link_exclude_patterns=["?asPDF", "?h=1&t="],
        ),
        limit=10,
    )

    assert len(items) == 1
    assert items[0].title == "Major AI infrastructure announcement"
    assert items[0].url.endswith("/company/newsroom/press-releases/gamma")
