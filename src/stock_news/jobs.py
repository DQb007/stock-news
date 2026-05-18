from __future__ import annotations

import traceback as traceback_module
from typing import Any

from rq import Queue

from stock_news.ai import assess_candidate_event, assessment_result_to_dict
from stock_news.company_ir import (
    company_ir_result_to_dict,
    ingest_company_ir_sources,
)
from stock_news.config import get_settings
from stock_news.db import SessionLocal
from stock_news.decisions import decide_ai_assessment, decision_result_to_dict
from stock_news.email import email_send_result_to_dict, send_push_email
from stock_news.ingestion import (
    enrich_raw_item,
    enrich_result_to_dict,
    ingest_result_to_dict,
    ingest_rss_feed,
)
from stock_news.normalization import normalize_raw_item, normalize_result_to_dict
from stock_news.queues import EnqueueResult, enqueue_result_to_dict, enqueue_task, job_id_for
from stock_news.rules import candidate_filter_result_to_dict, filter_candidate_event
from stock_news.sec_edgar import ingest_sec_edgar_8k, sec_edgar_result_to_dict


def _enqueue_many(results: list[EnqueueResult]) -> list[dict[str, object]]:
    return [enqueue_result_to_dict(result) for result in results]


def dead_letter_job(
    *,
    failed_job_id: str,
    failed_queue: str,
    exc_type: str,
    exc_message: str,
    traceback: str,
) -> dict[str, object]:
    return {
        "failed_job_id": failed_job_id,
        "failed_queue": failed_queue,
        "exc_type": exc_type,
        "exc_message": exc_message,
        "traceback": traceback,
    }


def dead_letter_callback(job: object, connection: object, *exc_info: object) -> None:
    exc_type = ""
    exc_message = ""
    formatted_traceback = ""
    if len(exc_info) >= 3:
        exc_type_obj, exc_value, exc_traceback = exc_info[:3]
        exc_type = getattr(exc_type_obj, "__name__", str(exc_type_obj))
        exc_message = str(exc_value)
        formatted_traceback = "".join(
            traceback_module.format_exception(exc_type_obj, exc_value, exc_traceback)
        )

    queue = Queue("dead_letter", connection=connection)
    failed_job_id = str(getattr(job, "id", "unknown"))
    failed_queue = str(getattr(job, "origin", "unknown"))
    queue.enqueue(
        dead_letter_job,
        kwargs={
            "failed_job_id": failed_job_id,
            "failed_queue": failed_queue,
            "exc_type": exc_type,
            "exc_message": exc_message,
            "traceback": formatted_traceback,
        },
        job_id=job_id_for("dead_letter", failed_job_id=failed_job_id),
        result_ttl=604800,
        failure_ttl=604800,
    )


def enqueue_ingest_rss_job(
    *, source_name: str, feed_url: str, limit: int | None = None
) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="ingest_rss",
        func=ingest_rss_job,
        kwargs={"source_name": source_name, "feed_url": feed_url, "limit": limit},
        on_failure=dead_letter_callback,
    )


def enqueue_ingest_company_ir_job(*, limit: int = 20) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="ingest_company_ir",
        func=ingest_company_ir_job,
        kwargs={"limit": limit},
        on_failure=dead_letter_callback,
    )


def enqueue_ingest_sec_edgar_job(*, limit: int = 5) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="ingest_sec_edgar",
        func=ingest_sec_edgar_job,
        kwargs={"limit": limit},
        on_failure=dead_letter_callback,
    )


def enqueue_enrich_raw_item_job(*, raw_item_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="enrich_raw_item",
        func=enrich_raw_item_job,
        kwargs={"raw_item_id": raw_item_id},
        on_failure=dead_letter_callback,
    )


def enqueue_normalize_raw_item_job(*, raw_item_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="normalize_raw_item",
        func=normalize_raw_item_job,
        kwargs={"raw_item_id": raw_item_id},
        on_failure=dead_letter_callback,
    )


def enqueue_filter_candidate_event_job(*, normalized_event_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="filter_candidate_event",
        func=filter_candidate_event_job,
        kwargs={"normalized_event_id": normalized_event_id},
        on_failure=dead_letter_callback,
    )


def enqueue_assess_candidate_event_job(*, candidate_event_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="assess_candidate_event",
        func=assess_candidate_event_job,
        kwargs={"candidate_event_id": candidate_event_id},
        on_failure=dead_letter_callback,
    )


def enqueue_decide_ai_assessment_job(*, ai_assessment_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="decide_ai_assessment",
        func=decide_ai_assessment_job,
        kwargs={"ai_assessment_id": ai_assessment_id},
        on_failure=dead_letter_callback,
    )


def enqueue_send_push_email_job(*, push_decision_id: int) -> EnqueueResult:
    settings = get_settings()
    return enqueue_task(
        settings,
        task_name="send_push_email",
        func=send_push_email_job,
        kwargs={"push_decision_id": push_decision_id},
        on_failure=dead_letter_callback,
    )


def ingest_rss_job(
    *, source_name: str, feed_url: str, limit: int | None = None, chain: bool = True
) -> dict[str, Any]:
    with SessionLocal() as session:
        result = ingest_rss_feed(
            session,
            source_name=source_name,
            feed_url=feed_url,
            limit=limit,
        )
    enqueued = (
        [
            enqueue_enrich_raw_item_job(raw_item_id=raw_item_id)
            for raw_item_id in result.raw_item_ids
        ]
        if chain
        else []
    )
    return {"result": ingest_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def ingest_company_ir_job(*, limit: int = 20, chain: bool = True) -> dict[str, Any]:
    with SessionLocal() as session:
        result = ingest_company_ir_sources(session, limit=limit)
    enqueued = (
        [
            enqueue_enrich_raw_item_job(raw_item_id=raw_item_id)
            for raw_item_id in result.raw_item_ids
        ]
        if chain
        else []
    )
    return {"result": company_ir_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def ingest_sec_edgar_job(*, limit: int = 5, chain: bool = True) -> dict[str, Any]:
    with SessionLocal() as session:
        result = ingest_sec_edgar_8k(session, limit=limit)
    enqueued = (
        [
            enqueue_enrich_raw_item_job(raw_item_id=raw_item_id)
            for raw_item_id in result.raw_item_ids
        ]
        if chain
        else []
    )
    return {"result": sec_edgar_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def enrich_raw_item_job(*, raw_item_id: int, chain: bool = True) -> dict[str, Any]:
    with SessionLocal() as session:
        result = enrich_raw_item(session, raw_item_id=raw_item_id)
    enqueued = []
    if chain and result.status == "enriched":
        enqueued.append(enqueue_normalize_raw_item_job(raw_item_id=raw_item_id))
    return {"result": enrich_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def normalize_raw_item_job(*, raw_item_id: int, chain: bool = True) -> dict[str, Any]:
    with SessionLocal() as session:
        result = normalize_raw_item(session, raw_item_id=raw_item_id)
    enqueued = []
    if chain and result.normalized_event_id is not None:
        enqueued.append(
            enqueue_filter_candidate_event_job(
                normalized_event_id=result.normalized_event_id
            )
        )
    return {"result": normalize_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def filter_candidate_event_job(
    *, normalized_event_id: int, chain: bool = True
) -> dict[str, Any]:
    with SessionLocal() as session:
        result = filter_candidate_event(session, normalized_event_id=normalized_event_id)
    enqueued = (
        [
            enqueue_assess_candidate_event_job(candidate_event_id=candidate_event_id)
            for candidate_event_id in result.candidate_event_ids
        ]
        if chain
        else []
    )
    return {
        "result": candidate_filter_result_to_dict(result),
        "enqueued": _enqueue_many(enqueued),
    }


def assess_candidate_event_job(*, candidate_event_id: int, chain: bool = True) -> dict[str, Any]:
    settings = get_settings()
    with SessionLocal() as session:
        result = assess_candidate_event(
            session,
            candidate_event_id=candidate_event_id,
            provider_name=settings.ai_provider,
        )
    enqueued = []
    if chain and result.ai_assessment_id is not None:
        enqueued.append(
            enqueue_decide_ai_assessment_job(ai_assessment_id=result.ai_assessment_id)
        )
    return {"result": assessment_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def decide_ai_assessment_job(*, ai_assessment_id: int, chain: bool = True) -> dict[str, Any]:
    with SessionLocal() as session:
        result = decide_ai_assessment(session, ai_assessment_id=ai_assessment_id)
    enqueued = []
    if chain and result.should_push:
        enqueued.append(enqueue_send_push_email_job(push_decision_id=result.push_decision_id))
    return {"result": decision_result_to_dict(result), "enqueued": _enqueue_many(enqueued)}


def send_push_email_job(*, push_decision_id: int) -> dict[str, Any]:
    settings = get_settings()
    with SessionLocal() as session:
        result = send_push_email(
            session,
            push_decision_id=push_decision_id,
            settings=settings,
        )
    return {"result": email_send_result_to_dict(result), "enqueued": []}
