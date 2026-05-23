from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from redis import Redis
from rq import Queue, Retry

from stock_news.config import Settings

DEFAULT_QUEUES = [
    "ingest.fetch",
    "news.enrich_content",
    "news.normalize",
    "news.filter_candidate",
    "news.ai_score",
    "push.decide",
    "email.send",
    "dead_letter",
]

QUEUE_BY_TASK = {
    "ingest_rss": "ingest.fetch",
    "ingest_company_ir": "ingest.fetch",
    "ingest_sec_edgar": "ingest.fetch",
    "enrich_raw_item": "news.enrich_content",
    "normalize_raw_item": "news.normalize",
    "filter_candidate_event": "news.filter_candidate",
    "assess_candidate_event": "news.ai_score",
    "decide_ai_assessment": "push.decide",
    "send_push_email": "email.send",
    "dead_letter": "dead_letter",
}


@dataclass(frozen=True)
class EnqueueResult:
    queue: str
    job_id: str
    status: str


def enqueue_result_to_dict(result: EnqueueResult) -> dict[str, object]:
    return {
        "queue": result.queue,
        "job_id": result.job_id,
        "status": result.status,
    }


def redis_connection(settings: Settings) -> Redis:
    return Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def job_id_for(task_name: str, **payload: Any) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]
    return f"stock-news-{task_name}-{digest}"


def enqueue_task(
    settings: Settings,
    *,
    task_name: str,
    func: Callable[..., object],
    kwargs: dict[str, Any],
    depends_on: str | None = None,
    on_failure: Callable[..., object] | None = None,
) -> EnqueueResult:
    queue_name = QUEUE_BY_TASK[task_name]
    connection = redis_connection(settings)
    queue = Queue(queue_name, connection=connection)
    job_id = job_id_for(task_name, **kwargs)
    existing = queue.fetch_job(job_id)
    if existing is not None:
        return EnqueueResult(queue_name, job_id, "exists")

    queue.enqueue(
        func,
        kwargs=kwargs,
        job_id=job_id,
        retry=Retry(max=3, interval=[60, 300, 900]),
        result_ttl=86400,
        failure_ttl=604800,
        depends_on=depends_on,
        on_failure=on_failure,
    )
    return EnqueueResult(queue_name, job_id, "queued")
