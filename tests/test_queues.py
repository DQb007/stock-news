from __future__ import annotations

from stock_news.queues import job_id_for


def test_job_id_is_stable_and_rq_safe() -> None:
    job_id = job_id_for("ingest_rss", source_name="finance-rss", feed_url="x", limit=1)

    assert job_id == job_id_for("ingest_rss", feed_url="x", limit=1, source_name="finance-rss")
    assert ":" not in job_id
    assert all(character.isalnum() or character in {"-", "_"} for character in job_id)


def test_job_id_changes_when_payload_changes() -> None:
    first = job_id_for("ingest_rss", source_name="finance-rss", feed_url="x", limit=1)
    second = job_id_for("ingest_rss", source_name="finance-rss", feed_url="x", limit=2)

    assert first != second


def test_company_ir_job_id_is_stable() -> None:
    job_id = job_id_for("ingest_company_ir", limit=20)

    assert job_id == job_id_for("ingest_company_ir", limit=20)
    assert ":" not in job_id


def test_sec_edgar_job_id_is_stable() -> None:
    job_id = job_id_for("ingest_sec_edgar", limit=5)

    assert job_id == job_id_for("ingest_sec_edgar", limit=5)
    assert ":" not in job_id
