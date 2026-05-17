from __future__ import annotations

import argparse
import os
import sys

from stock_news.config import get_settings
from stock_news.logging import configure_logging
from stock_news.queues import DEFAULT_QUEUES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Start stock news RQ worker.")
    parser.add_argument(
        "queues",
        nargs="*",
        default=DEFAULT_QUEUES,
        help="Queue names to listen on. Defaults to all MVP queues.",
    )
    parser.add_argument(
        "--burst",
        action="store_true",
        help="Process currently queued jobs and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)

    try:
        from redis import Redis
        from rq import Queue, SimpleWorker, Worker
    except ModuleNotFoundError as exc:
        parser.error(f"missing dependency: {exc.name}. Run `python -m pip install -e .[dev]`.")

    redis_conn = Redis.from_url(settings.redis_url)
    queues = [Queue(name, connection=redis_conn) for name in args.queues]
    worker_class = SimpleWorker if os.name == "nt" else Worker
    worker = worker_class(queues, connection=redis_conn)
    worker.work(burst=args.burst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
