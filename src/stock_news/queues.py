from __future__ import annotations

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
