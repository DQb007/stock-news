from __future__ import annotations

from stock_news import scheduler
from stock_news.queues import EnqueueResult


def test_scheduler_run_once_enqueues_official_sources(monkeypatch) -> None:
    monkeypatch.setattr(
        scheduler,
        "enqueue_ingest_company_ir_job",
        lambda *, limit: EnqueueResult("ingest.fetch", f"company-{limit}", "queued"),
    )
    monkeypatch.setattr(
        scheduler,
        "enqueue_ingest_sec_edgar_job",
        lambda *, limit: EnqueueResult("ingest.fetch", f"sec-{limit}", "queued"),
    )

    result = scheduler.run_once(company_ir_limit=3, sec_limit=2)

    assert result.jobs == [
        {"queue": "ingest.fetch", "job_id": "company-3", "status": "queued"},
        {"queue": "ingest.fetch", "job_id": "sec-2", "status": "queued"},
    ]
