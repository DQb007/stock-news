from __future__ import annotations

import time
from dataclasses import dataclass

from stock_news.jobs import enqueue_ingest_company_ir_job, enqueue_ingest_sec_edgar_job
from stock_news.queues import enqueue_result_to_dict


@dataclass(frozen=True)
class SchedulerRunResult:
    jobs: list[dict[str, object]]


def scheduler_result_to_dict(result: SchedulerRunResult) -> dict[str, object]:
    return {"jobs": result.jobs}


def run_once(*, company_ir_limit: int = 20, sec_limit: int = 5) -> SchedulerRunResult:
    results = [
        enqueue_ingest_company_ir_job(limit=company_ir_limit),
        enqueue_ingest_sec_edgar_job(limit=sec_limit),
    ]
    return SchedulerRunResult([enqueue_result_to_dict(result) for result in results])


def run_loop(
    *,
    interval_seconds: int,
    company_ir_limit: int = 20,
    sec_limit: int = 5,
    iterations: int | None = None,
) -> None:
    completed = 0
    while True:
        run_once(company_ir_limit=company_ir_limit, sec_limit=sec_limit)
        completed += 1
        if iterations is not None and completed >= iterations:
            return
        time.sleep(interval_seconds)
