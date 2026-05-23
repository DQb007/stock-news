from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from stock_news.tracing import (
    TraceContext,
    begin_trace,
    dead_letter_status_counts,
    fail_trace,
    finish_trace,
    list_dead_letters,
    list_traces,
    record_dead_letter,
    trace_status_counts,
)


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE pipeline_traces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_key VARCHAR(128) NOT NULL UNIQUE,
                    job_id VARCHAR(255),
                    queue_name VARCHAR(128),
                    task_name VARCHAR(128) NOT NULL,
                    status VARCHAR(64) NOT NULL,
                    entity_type VARCHAR(64),
                    entity_id BIGINT,
                    payload_json JSON,
                    result_json JSON,
                    error_message TEXT,
                    started_at DATETIME,
                    finished_at DATETIME,
                    duration_ms INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE dead_letter_jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    failed_job_id VARCHAR(255) NOT NULL UNIQUE,
                    failed_queue VARCHAR(128) NOT NULL,
                    task_name VARCHAR(128),
                    status VARCHAR(64) DEFAULT 'open' NOT NULL,
                    exc_type VARCHAR(255),
                    exc_message TEXT,
                    traceback TEXT,
                    payload_json JSON,
                    replayed_job_id VARCHAR(255),
                    replayed_at DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
                """
            )
        )
    return sessionmaker(bind=engine, expire_on_commit=False)


def test_trace_lifecycle_records_duration_and_result(session_factory) -> None:
    with session_factory() as session:
        trace = begin_trace(
            session,
            TraceContext(
                trace_key="job-1",
                job_id="job-1",
                queue_name="news.normalize",
                task_name="normalize_raw_item",
                payload={"raw_item_id": 123},
            ),
        )
        finished = finish_trace(session, trace, {"result": {"status": "created"}})

        assert finished.status == "succeeded"
        assert finished.entity_type == "raw_item"
        assert finished.entity_id == 123
        assert finished.result_json == {"result": {"status": "created"}}
        assert finished.duration_ms is not None


def test_trace_failure_is_queryable(session_factory) -> None:
    with session_factory() as session:
        trace = begin_trace(
            session,
            TraceContext(
                trace_key="job-2",
                job_id="job-2",
                queue_name="email.send",
                task_name="send_push_email",
                payload={"push_decision_id": 7},
            ),
        )
        fail_trace(session, trace, RuntimeError("smtp failed"))

        failures = list_traces(session, status="failed", limit=10)
        assert len(failures) == 1
        assert failures[0].task_name == "send_push_email"
        assert failures[0].error_message == "smtp failed"
        assert trace_status_counts(session) == [{"status": "failed", "count": 1}]


def test_dead_letter_record_is_upserted_and_counted(session_factory) -> None:
    with session_factory() as session:
        first = record_dead_letter(
            session,
            failed_job_id="job-3",
            failed_queue="email.send",
            task_name="send_push_email",
            exc_type="RuntimeError",
            exc_message="smtp failed",
            traceback="traceback",
            payload={"push_decision_id": 9},
        )
        second = record_dead_letter(
            session,
            failed_job_id="job-3",
            failed_queue="email.send",
            task_name="send_push_email",
            exc_type="RuntimeError",
            exc_message="smtp failed again",
            traceback="traceback 2",
            payload={"push_decision_id": 9},
        )

        assert first.id == second.id
        rows = list_dead_letters(session, status="open", limit=10)
        assert len(rows) == 1
        assert rows[0].exc_message == "smtp failed again"
        assert dead_letter_status_counts(session) == [{"status": "open", "count": 1}]
