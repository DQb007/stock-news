from __future__ import annotations

from stock_news.models import RawItem, WatchlistSymbol
from stock_news.normalization import match_watchlist_symbol


def test_match_watchlist_symbol_uses_word_boundaries_for_aliases() -> None:
    raw_item = RawItem(
        raw_title="NVS Pluvicto data in metastatic prostate cancer",
        raw_summary="Novartis announced a clinical update.",
        raw_body="The word metastatic must not match the short social-network alias.",
    )
    symbols = [
        WatchlistSymbol(
            ticker="META",
            company_name="Meta Platforms, Inc.",
            aliases=["Meta", "Facebook"],
        ),
        WatchlistSymbol(
            ticker="NVS",
            company_name="Novartis AG",
            aliases=["Novartis", "Pluvicto"],
        ),
    ]

    symbol = match_watchlist_symbol(raw_item, symbols)

    assert symbol is not None
    assert symbol.ticker == "NVS"


def test_match_watchlist_symbol_prefers_ingested_ticker_prefix() -> None:
    raw_item = RawItem(
        raw_title="NVS Press release May 17, 2026 Pluvicto clinical update",
        raw_summary="Novartis announced new data.",
        raw_body="The page footer contains a standalone Meta link that should not win.",
    )
    symbols = [
        WatchlistSymbol(
            ticker="META",
            company_name="Meta Platforms, Inc.",
            aliases=["Meta", "Facebook"],
        ),
        WatchlistSymbol(
            ticker="NVS",
            company_name="Novartis AG",
            aliases=["Novartis", "Pluvicto"],
        ),
    ]

    symbol = match_watchlist_symbol(raw_item, symbols)

    assert symbol is not None
    assert symbol.ticker == "NVS"
