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

    symbols_parser = subparsers.add_parser("symbols", help="Manage watchlist symbols.")
    symbols_subparsers = symbols_parser.add_subparsers(dest="symbols_command", required=True)
    symbols_list = symbols_subparsers.add_parser("list", help="List watchlist symbols.")
    symbols_list.add_argument("--enabled", choices=["all", "true", "false"], default="all")
    symbols_add = symbols_subparsers.add_parser("upsert", help="Create or update a symbol.")
    symbols_add.add_argument("--ticker", required=True)
    symbols_add.add_argument("--company-name", required=True)
    symbols_add.add_argument("--aliases", default="")
    symbols_add.add_argument("--sector", default="")
    symbols_add.add_argument("--priority-weight", type=int, default=100)
    symbols_add.add_argument("--enabled", choices=["true", "false"], default="true")
    symbols_set = symbols_subparsers.add_parser("set-enabled", help="Enable or disable a symbol.")
    symbols_set.add_argument("--ticker", required=True)
    symbols_set.add_argument("--enabled", choices=["true", "false"], required=True)
    symbols_delete = symbols_subparsers.add_parser("delete", help="Delete a watchlist symbol.")
    symbols_delete.add_argument("--ticker", required=True)

    sources_parser = subparsers.add_parser("sources", help="Manage news sources.")
    sources_subparsers = sources_parser.add_subparsers(dest="sources_command", required=True)
    sources_list = sources_subparsers.add_parser("list", help="List news sources.")
    sources_list.add_argument("--enabled", choices=["all", "true", "false"], default="all")
    sources_set = sources_subparsers.add_parser("set-enabled", help="Enable or disable a source.")
    sources_set.add_argument("--name", required=True)
    sources_set.add_argument("--enabled", choices=["true", "false"], required=True)
    return parser


def _print_results(results: list[object]) -> int:
    payload = [result.as_dict() for result in results]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if all(result.status == "ok" for result in results) else 1


def _parse_optional_bool(value: str) -> bool | None:
    if value == "all":
        return None
    return value == "true"


def _parse_bool(value: str) -> bool:
    return value == "true"


def _print_json(payload: object) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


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

    if args.command == "symbols":
        from stock_news.admin import (
            delete_symbol,
            list_symbols,
            set_symbol_enabled,
            symbol_to_dict,
            upsert_symbol,
        )
        from stock_news.db import SessionLocal

        with SessionLocal() as session:
            if args.symbols_command == "list":
                symbols = list_symbols(session, enabled=_parse_optional_bool(args.enabled))
                return _print_json([symbol_to_dict(symbol) for symbol in symbols])
            if args.symbols_command == "upsert":
                symbol = upsert_symbol(
                    session,
                    ticker=args.ticker,
                    company_name=args.company_name,
                    aliases=args.aliases,
                    sector=args.sector,
                    enabled=_parse_bool(args.enabled),
                    priority_weight=args.priority_weight,
                )
                return _print_json(symbol_to_dict(symbol))
            if args.symbols_command == "set-enabled":
                symbol = set_symbol_enabled(
                    session,
                    ticker=args.ticker,
                    enabled=_parse_bool(args.enabled),
                )
                return _print_json(symbol_to_dict(symbol))
            if args.symbols_command == "delete":
                deleted = delete_symbol(session, ticker=args.ticker)
                return _print_json({"deleted": deleted, "ticker": args.ticker.strip().upper()})

    if args.command == "sources":
        from stock_news.admin import list_sources, set_source_enabled, source_to_dict
        from stock_news.db import SessionLocal

        with SessionLocal() as session:
            if args.sources_command == "list":
                sources = list_sources(session, enabled=_parse_optional_bool(args.enabled))
                return _print_json([source_to_dict(source) for source in sources])
            if args.sources_command == "set-enabled":
                source = set_source_enabled(
                    session,
                    name=args.name,
                    enabled=_parse_bool(args.enabled),
                )
                return _print_json(source_to_dict(source))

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
