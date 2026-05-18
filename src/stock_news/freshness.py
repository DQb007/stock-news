from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from stock_news.models import RawItem


@dataclass(frozen=True)
class FreshnessResult:
    is_fresh: bool
    age_hours: float | None
    max_age_hours: int


def raw_item_time(raw_item: RawItem) -> datetime | None:
    return raw_item.published_at or raw_item.fetched_at


def evaluate_raw_item_freshness(
    raw_item: RawItem,
    *,
    max_age_hours: int,
    now: datetime | None = None,
) -> FreshnessResult:
    event_time = raw_item_time(raw_item)
    if event_time is None:
        return FreshnessResult(True, None, max_age_hours)

    resolved_now = now or datetime.now(UTC).replace(tzinfo=None)
    if resolved_now.tzinfo is not None:
        resolved_now = resolved_now.astimezone(UTC).replace(tzinfo=None)
    if event_time.tzinfo is not None:
        event_time = event_time.astimezone(UTC).replace(tzinfo=None)

    age = resolved_now - event_time
    if age < timedelta(0):
        return FreshnessResult(True, 0.0, max_age_hours)
    age_hours = age.total_seconds() / 3600
    return FreshnessResult(age_hours <= max_age_hours, age_hours, max_age_hours)


def freshness_rejection_reason(result: FreshnessResult) -> str:
    if result.age_hours is None:
        return f"新闻时效性未知，按最新处理；最大允许 {result.max_age_hours} 小时"
    return f"新闻时效性不足：{result.age_hours:.1f} 小时 > {result.max_age_hours} 小时"
