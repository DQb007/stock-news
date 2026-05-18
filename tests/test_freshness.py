from __future__ import annotations

from datetime import datetime, timedelta

from stock_news.freshness import evaluate_raw_item_freshness, freshness_rejection_reason
from stock_news.models import RawItem


def test_freshness_accepts_recent_news() -> None:
    now = datetime(2026, 5, 18, 12, 0, 0)
    raw_item = RawItem(published_at=now - timedelta(hours=2))

    result = evaluate_raw_item_freshness(raw_item, max_age_hours=24, now=now)

    assert result.is_fresh is True
    assert result.age_hours == 2


def test_freshness_rejects_stale_news() -> None:
    now = datetime(2026, 5, 18, 12, 0, 0)
    raw_item = RawItem(published_at=now - timedelta(hours=25, minutes=30))

    result = evaluate_raw_item_freshness(raw_item, max_age_hours=24, now=now)

    assert result.is_fresh is False
    assert freshness_rejection_reason(result) == "新闻时效性不足：25.5 小时 > 24 小时"
