from __future__ import annotations

import argparse
import json
import sys

from stock_news.checks import check_mysql, check_redis, run_checks
from stock_news.config import get_settings
from stock_news.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Stock news system management CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Check service connectivity.")
    check_parser.add_argument(
        "--target",
        choices=["all", "mysql", "redis"],
        default="all",
        help="Connectivity target.",
    )

    subparsers.add_parser("print-config", help="Print redacted runtime configuration.")
    subparsers.add_parser("seed-defaults", help="Insert or update default source configuration.")
    return parser


def _print_results(results: list[object]) -> int:
    payload = [result.as_dict() for result in results]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if all(result.status == "ok" for result in results) else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)

    if args.command == "print-config":
        print(json.dumps(settings.redacted(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "seed-defaults":
        from stock_news.db import SessionLocal
        from stock_news.seeds import seed_default_news_sources

        with SessionLocal() as session:
            changed = seed_default_news_sources(session)
        print(json.dumps({"changed": changed}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "check":
        if args.target == "mysql":
            return _print_results([check_mysql(settings)])
        if args.target == "redis":
            return _print_results([check_redis(settings)])
        return _print_results(run_checks(settings))

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
