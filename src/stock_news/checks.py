from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from stock_news.config import Settings

CheckStatus = Literal["ok", "error"]


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: CheckStatus
    latency_ms: float | None = None
    detail: str = ""

    def as_dict(self) -> dict[str, str | float | None]:
        return {
            "name": self.name,
            "status": self.status,
            "latency_ms": self.latency_ms,
            "detail": self.detail,
        }


def check_mysql(settings: Settings) -> CheckResult:
    start = perf_counter()
    try:
        from sqlalchemy import create_engine, text
    except ModuleNotFoundError as exc:
        return CheckResult(
            name="mysql",
            status="error",
            detail=f"missing dependency: {exc.name}. Run `python -m pip install -e .[dev]`.",
        )

    try:
        engine = create_engine(settings.mysql_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
    except Exception as exc:  # noqa: BLE001
        return CheckResult(name="mysql", status="error", detail=str(exc))

    return CheckResult(name="mysql", status="ok", latency_ms=(perf_counter() - start) * 1000)


def check_redis(settings: Settings) -> CheckResult:
    start = perf_counter()
    try:
        from redis import Redis
    except ModuleNotFoundError as exc:
        return CheckResult(
            name="redis",
            status="error",
            detail=f"missing dependency: {exc.name}. Run `python -m pip install -e .[dev]`.",
        )

    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=3, socket_timeout=3)
        client.ping()
        client.close()
    except Exception as exc:  # noqa: BLE001
        return CheckResult(name="redis", status="error", detail=str(exc))

    return CheckResult(name="redis", status="ok", latency_ms=(perf_counter() - start) * 1000)


def run_checks(settings: Settings) -> list[CheckResult]:
    return [check_mysql(settings), check_redis(settings)]
