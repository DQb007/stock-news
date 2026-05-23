from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select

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

    recipients_parser = subparsers.add_parser("recipients", help="Manage email recipients.")
    recipients_subparsers = recipients_parser.add_subparsers(
        dest="recipients_command", required=True
    )
    recipients_list = recipients_subparsers.add_parser("list", help="List email recipients.")
    recipients_list.add_argument("--group", default="")
    recipients_list.add_argument("--enabled", choices=["all", "true", "false"], default="all")
    recipients_upsert = recipients_subparsers.add_parser(
        "upsert", help="Create or update an email recipient."
    )
    recipients_upsert.add_argument("--email", required=True)
    recipients_upsert.add_argument("--name", default="")
    recipients_upsert.add_argument("--group", default="internal-team")
    recipients_upsert.add_argument("--enabled", choices=["true", "false"], default="true")
    recipients_upsert.add_argument("--notes", default="")
    recipients_set = recipients_subparsers.add_parser(
        "set-enabled", help="Enable or disable an email recipient."
    )
    recipients_set.add_argument("--email", required=True)
    recipients_set.add_argument("--enabled", choices=["true", "false"], required=True)
    recipients_delete = recipients_subparsers.add_parser(
        "delete", help="Delete an email recipient."
    )
    recipients_delete.add_argument("--email", required=True)

    admin_users_parser = subparsers.add_parser("admin-users", help="Manage admin users.")
    admin_users_subparsers = admin_users_parser.add_subparsers(
        dest="admin_users_command", required=True
    )
    admin_users_subparsers.add_parser("list", help="List admin users.")
    admin_users_create = admin_users_subparsers.add_parser(
        "create", help="Create an admin user."
    )
    admin_users_create.add_argument("--email", required=True)
    admin_users_create.add_argument("--password", required=True)
    admin_users_create.add_argument(
        "--role", choices=["viewer", "operator", "admin"], default="viewer"
    )
    admin_users_create.add_argument("--enabled", choices=["true", "false"], default="true")
    admin_users_set_enabled = admin_users_subparsers.add_parser(
        "set-enabled", help="Enable or disable an admin user."
    )
    admin_users_set_enabled.add_argument("--email", required=True)
    admin_users_set_enabled.add_argument("--enabled", choices=["true", "false"], required=True)
    admin_users_set_role = admin_users_subparsers.add_parser(
        "set-role", help="Change an admin user's role."
    )
    admin_users_set_role.add_argument("--email", required=True)
    admin_users_set_role.add_argument(
        "--role", choices=["viewer", "operator", "admin"], required=True
    )
    admin_users_reset_password = admin_users_subparsers.add_parser(
        "reset-password", help="Reset an admin user's password."
    )
    admin_users_reset_password.add_argument("--email", required=True)
    admin_users_reset_password.add_argument("--password", required=True)

    ingest_parser = subparsers.add_parser("ingest", help="Fetch and enrich news items.")
    ingest_subparsers = ingest_parser.add_subparsers(dest="ingest_command", required=True)
    ingest_rss = ingest_subparsers.add_parser("rss", help="Discover raw items from an RSS feed.")
    ingest_rss.add_argument("--source-name", default="finance-rss")
    ingest_rss.add_argument("--feed-url", required=True)
    ingest_rss.add_argument("--limit", type=int, default=None)
    ingest_enrich = ingest_subparsers.add_parser("enrich", help="Enrich one raw item.")
    ingest_enrich.add_argument("--raw-item-id", type=int, required=True)
    ingest_enrich_pending = ingest_subparsers.add_parser(
        "enrich-pending", help="Enrich pending raw items."
    )
    ingest_enrich_pending.add_argument("--limit", type=int, default=20)
    ingest_list = ingest_subparsers.add_parser("raw-items", help="List raw items.")
    ingest_list.add_argument("--status", default="")
    ingest_list.add_argument("--limit", type=int, default=20)
    ingest_delete = ingest_subparsers.add_parser("delete-raw-item", help="Delete one raw item.")
    ingest_delete.add_argument("--raw-item-id", type=int, required=True)
    ingest_company_ir = ingest_subparsers.add_parser(
        "company-ir", help="Discover raw items from configured company IR sources."
    )
    ingest_company_ir.add_argument("--limit", type=int, default=20)
    ingest_sec_edgar = ingest_subparsers.add_parser(
        "sec-edgar", help="Discover recent SEC EDGAR 8-K filings."
    )
    ingest_sec_edgar.add_argument("--limit", type=int, default=5)

    normalize_parser = subparsers.add_parser("normalize", help="Normalize enriched raw items.")
    normalize_subparsers = normalize_parser.add_subparsers(
        dest="normalize_command", required=True
    )
    normalize_one = normalize_subparsers.add_parser("one", help="Normalize one raw item.")
    normalize_one.add_argument("--raw-item-id", type=int, required=True)
    normalize_pending = normalize_subparsers.add_parser(
        "pending", help="Normalize pending enriched raw items."
    )
    normalize_pending.add_argument("--limit", type=int, default=20)
    normalize_list = normalize_subparsers.add_parser("events", help="List normalized events.")
    normalize_list.add_argument("--ticker", default="")
    normalize_list.add_argument("--limit", type=int, default=20)
    normalize_delete = normalize_subparsers.add_parser(
        "delete-event", help="Delete one normalized event."
    )
    normalize_delete.add_argument("--normalized-event-id", type=int, required=True)

    candidates_parser = subparsers.add_parser("candidates", help="Apply candidate rules.")
    candidates_subparsers = candidates_parser.add_subparsers(
        dest="candidates_command", required=True
    )
    candidates_one = candidates_subparsers.add_parser(
        "filter", help="Apply rules to one normalized event."
    )
    candidates_one.add_argument("--normalized-event-id", type=int, required=True)
    candidates_pending = candidates_subparsers.add_parser(
        "filter-pending", help="Apply rules to normalized events."
    )
    candidates_pending.add_argument("--limit", type=int, default=20)
    candidates_list = candidates_subparsers.add_parser("list", help="List candidate events.")
    candidates_list.add_argument("--event-type", default="")
    candidates_list.add_argument("--limit", type=int, default=20)

    ai_parser = subparsers.add_parser("ai", help="Assess candidate events.")
    ai_subparsers = ai_parser.add_subparsers(dest="ai_command", required=True)
    ai_assess = ai_subparsers.add_parser("assess", help="Assess one candidate event.")
    ai_assess.add_argument("--candidate-event-id", type=int, required=True)
    ai_pending = ai_subparsers.add_parser("assess-pending", help="Assess pending candidates.")
    ai_pending.add_argument("--limit", type=int, default=20)
    ai_list = ai_subparsers.add_parser("list", help="List AI assessments.")
    ai_list.add_argument("--event-type", default="")
    ai_list.add_argument("--limit", type=int, default=20)

    decisions_parser = subparsers.add_parser("decisions", help="Create push decisions.")
    decisions_subparsers = decisions_parser.add_subparsers(
        dest="decisions_command", required=True
    )
    decisions_one = decisions_subparsers.add_parser(
        "decide", help="Decide whether one AI assessment should be pushed."
    )
    decisions_one.add_argument("--ai-assessment-id", type=int, required=True)
    decisions_pending = decisions_subparsers.add_parser(
        "decide-pending", help="Decide pending AI assessments."
    )
    decisions_pending.add_argument("--limit", type=int, default=20)
    decisions_list = decisions_subparsers.add_parser("list", help="List push decisions.")
    decisions_list.add_argument("--should-push", choices=["all", "true", "false"], default="all")
    decisions_list.add_argument("--limit", type=int, default=20)

    email_parser = subparsers.add_parser("email", help="Send Chinese push emails.")
    email_subparsers = email_parser.add_subparsers(dest="email_command", required=True)
    email_preview = email_subparsers.add_parser("preview", help="Preview one email body.")
    email_preview.add_argument("--push-decision-id", type=int, required=True)
    email_send = email_subparsers.add_parser("send", help="Send one approved push email.")
    email_send.add_argument("--push-decision-id", type=int, required=True)
    email_test = email_subparsers.add_parser("test-send", help="Send one HTML test email.")
    email_test.add_argument("--to", required=True)
    email_test.add_argument("--subject", default="【测试】超级利好邮件样式预览")
    email_pending = email_subparsers.add_parser("send-pending", help="Send pending emails.")
    email_pending.add_argument("--limit", type=int, default=20)
    email_retry = email_subparsers.add_parser("retry", help="Retry one failed email delivery.")
    email_retry.add_argument("--email-delivery-id", type=int, required=True)
    email_list = email_subparsers.add_parser("list", help="List email deliveries.")
    email_list.add_argument("--status", default="")
    email_list.add_argument("--limit", type=int, default=20)

    queue_parser = subparsers.add_parser("queue", help="Manage RQ jobs.")
    queue_subparsers = queue_parser.add_subparsers(dest="queue_command", required=True)
    queue_status = queue_subparsers.add_parser("status", help="Show queue counts.")
    queue_status.add_argument("--queues", nargs="*", default=[])
    queue_rss = queue_subparsers.add_parser("enqueue-rss", help="Enqueue an RSS ingestion job.")
    queue_rss.add_argument("--source-name", default="finance-rss")
    queue_rss.add_argument("--feed-url", required=True)
    queue_rss.add_argument("--limit", type=int, default=None)
    queue_company_ir = queue_subparsers.add_parser(
        "enqueue-company-ir", help="Enqueue configured company IR ingestion."
    )
    queue_company_ir.add_argument("--limit", type=int, default=20)
    queue_sec_edgar = queue_subparsers.add_parser(
        "enqueue-sec-edgar", help="Enqueue SEC EDGAR 8-K ingestion."
    )
    queue_sec_edgar.add_argument("--limit", type=int, default=5)
    queue_enrich = queue_subparsers.add_parser("enqueue-enrich", help="Enqueue enrichment.")
    queue_enrich.add_argument("--raw-item-id", type=int, required=True)
    queue_normalize = queue_subparsers.add_parser("enqueue-normalize", help="Enqueue normalize.")
    queue_normalize.add_argument("--raw-item-id", type=int, required=True)
    queue_candidates = queue_subparsers.add_parser(
        "enqueue-candidates", help="Enqueue candidate rules."
    )
    queue_candidates.add_argument("--normalized-event-id", type=int, required=True)
    queue_ai = queue_subparsers.add_parser("enqueue-ai", help="Enqueue AI assessment.")
    queue_ai.add_argument("--candidate-event-id", type=int, required=True)
    queue_decision = queue_subparsers.add_parser("enqueue-decision", help="Enqueue decision.")
    queue_decision.add_argument("--ai-assessment-id", type=int, required=True)
    queue_email = queue_subparsers.add_parser("enqueue-email", help="Enqueue email send.")
    queue_email.add_argument("--push-decision-id", type=int, required=True)

    scheduler_parser = subparsers.add_parser("scheduler", help="Schedule recurring ingestion.")
    scheduler_subparsers = scheduler_parser.add_subparsers(
        dest="scheduler_command", required=True
    )
    scheduler_once = scheduler_subparsers.add_parser("run-once", help="Enqueue one ingestion pass.")
    scheduler_once.add_argument("--company-ir-limit", type=int, default=20)
    scheduler_once.add_argument("--sec-limit", type=int, default=5)
    scheduler_loop = scheduler_subparsers.add_parser("loop", help="Run scheduler loop.")
    scheduler_loop.add_argument("--interval-seconds", type=int, default=600)
    scheduler_loop.add_argument("--company-ir-limit", type=int, default=20)
    scheduler_loop.add_argument("--sec-limit", type=int, default=5)

    monitor_parser = subparsers.add_parser("monitor", help="Show monitoring summaries.")
    monitor_subparsers = monitor_parser.add_subparsers(dest="monitor_command", required=True)
    monitor_subparsers.add_parser("summary", help="Show system summary.")

    pipeline_parser = subparsers.add_parser("pipeline", help="Inspect pipeline traces.")
    pipeline_subparsers = pipeline_parser.add_subparsers(
        dest="pipeline_command", required=True
    )
    pipeline_traces = pipeline_subparsers.add_parser("traces", help="List pipeline traces.")
    pipeline_traces.add_argument("--status", default="")
    pipeline_traces.add_argument("--task-name", default="")
    pipeline_traces.add_argument("--limit", type=int, default=20)

    dead_letter_parser = subparsers.add_parser(
        "dead-letter", help="Inspect and replay failed jobs."
    )
    dead_letter_subparsers = dead_letter_parser.add_subparsers(
        dest="dead_letter_command", required=True
    )
    dead_letter_list = dead_letter_subparsers.add_parser("list", help="List dead letters.")
    dead_letter_list.add_argument("--status", default="")
    dead_letter_list.add_argument("--limit", type=int, default=20)
    dead_letter_replay = dead_letter_subparsers.add_parser(
        "replay", help="Replay one dead letter job."
    )
    dead_letter_replay.add_argument("--dead-letter-id", type=int, required=True)
    dead_letter_ignore = dead_letter_subparsers.add_parser(
        "ignore", help="Mark one dead letter as ignored."
    )
    dead_letter_ignore.add_argument("--dead-letter-id", type=int, required=True)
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
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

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

    if args.command == "recipients":
        from stock_news.admin import (
            delete_recipient,
            list_recipients,
            recipient_to_dict,
            set_recipient_enabled,
            upsert_recipient,
        )
        from stock_news.db import SessionLocal

        with SessionLocal() as session:
            if args.recipients_command == "list":
                recipients = list_recipients(
                    session,
                    recipient_group=args.group or None,
                    enabled=_parse_optional_bool(args.enabled),
                )
                return _print_json(
                    [recipient_to_dict(recipient) for recipient in recipients]
                )
            if args.recipients_command == "upsert":
                recipient = upsert_recipient(
                    session,
                    email=args.email,
                    name=args.name,
                    recipient_group=args.group,
                    enabled=_parse_bool(args.enabled),
                    notes=args.notes,
                )
                return _print_json(recipient_to_dict(recipient))
            if args.recipients_command == "set-enabled":
                recipient = set_recipient_enabled(
                    session,
                    email=args.email,
                    enabled=_parse_bool(args.enabled),
                )
                return _print_json(recipient_to_dict(recipient))
            if args.recipients_command == "delete":
                normalized_email = args.email.strip().lower()
                deleted = delete_recipient(session, email=args.email)
                return _print_json({"deleted": deleted, "email": normalized_email})

    if args.command == "admin-users":
        from stock_news.admin_auth import (
            admin_user_to_dict,
            create_admin_user,
            list_admin_users,
            reset_admin_user_password,
            set_admin_user_enabled,
            set_admin_user_role,
        )
        from stock_news.db import SessionLocal

        with SessionLocal() as session:
            if args.admin_users_command == "list":
                users = list_admin_users(session)
                return _print_json([admin_user_to_dict(user) for user in users])
            if args.admin_users_command == "create":
                user = create_admin_user(
                    session,
                    email=args.email,
                    password=args.password,
                    role=args.role,
                    enabled=_parse_bool(args.enabled),
                )
                return _print_json(admin_user_to_dict(user))
            if args.admin_users_command == "set-enabled":
                user = set_admin_user_enabled(
                    session,
                    email=args.email,
                    enabled=_parse_bool(args.enabled),
                )
                return _print_json(admin_user_to_dict(user))
            if args.admin_users_command == "set-role":
                user = set_admin_user_role(session, email=args.email, role=args.role)
                return _print_json(admin_user_to_dict(user))
            if args.admin_users_command == "reset-password":
                user = reset_admin_user_password(
                    session,
                    email=args.email,
                    password=args.password,
                )
                return _print_json(admin_user_to_dict(user))

    if args.command == "ingest":
        from stock_news.company_ir import company_ir_result_to_dict, ingest_company_ir_sources
        from stock_news.db import SessionLocal
        from stock_news.ingestion import (
            delete_raw_item,
            enrich_pending_raw_items,
            enrich_raw_item,
            enrich_result_to_dict,
            ingest_result_to_dict,
            ingest_rss_feed,
            list_raw_items,
            raw_item_to_dict,
        )
        from stock_news.sec_edgar import ingest_sec_edgar_8k, sec_edgar_result_to_dict

        with SessionLocal() as session:
            if args.ingest_command == "rss":
                result = ingest_rss_feed(
                    session,
                    source_name=args.source_name,
                    feed_url=args.feed_url,
                    limit=args.limit,
                )
                return _print_json(ingest_result_to_dict(result))
            if args.ingest_command == "enrich":
                result = enrich_raw_item(session, raw_item_id=args.raw_item_id)
                return _print_json(enrich_result_to_dict(result))
            if args.ingest_command == "enrich-pending":
                results = enrich_pending_raw_items(session, limit=args.limit)
                return _print_json([enrich_result_to_dict(result) for result in results])
            if args.ingest_command == "raw-items":
                raw_items = list_raw_items(
                    session,
                    status=args.status or None,
                    limit=args.limit,
                )
                return _print_json([raw_item_to_dict(raw_item) for raw_item in raw_items])
            if args.ingest_command == "delete-raw-item":
                deleted = delete_raw_item(session, raw_item_id=args.raw_item_id)
                return _print_json({"deleted": deleted, "raw_item_id": args.raw_item_id})
            if args.ingest_command == "company-ir":
                result = ingest_company_ir_sources(session, limit=args.limit)
                return _print_json(company_ir_result_to_dict(result))
            if args.ingest_command == "sec-edgar":
                result = ingest_sec_edgar_8k(session, limit=args.limit)
                return _print_json(sec_edgar_result_to_dict(result))

    if args.command == "normalize":
        from stock_news.db import SessionLocal
        from stock_news.normalization import (
            delete_normalized_event,
            list_normalized_events,
            normalize_pending_raw_items,
            normalize_raw_item,
            normalize_result_to_dict,
            normalized_event_to_dict,
        )

        with SessionLocal() as session:
            if args.normalize_command == "one":
                result = normalize_raw_item(session, raw_item_id=args.raw_item_id)
                return _print_json(normalize_result_to_dict(result))
            if args.normalize_command == "pending":
                results = normalize_pending_raw_items(session, limit=args.limit)
                return _print_json([normalize_result_to_dict(result) for result in results])
            if args.normalize_command == "events":
                events = list_normalized_events(
                    session,
                    ticker=args.ticker or None,
                    limit=args.limit,
                )
                return _print_json([normalized_event_to_dict(event) for event in events])
            if args.normalize_command == "delete-event":
                deleted = delete_normalized_event(
                    session, normalized_event_id=args.normalized_event_id
                )
                return _print_json(
                    {"deleted": deleted, "normalized_event_id": args.normalized_event_id}
                )

    if args.command == "candidates":
        from stock_news.db import SessionLocal
        from stock_news.rules import (
            candidate_event_to_dict,
            candidate_filter_result_to_dict,
            filter_candidate_event,
            filter_pending_normalized_events,
            list_candidate_events,
        )

        with SessionLocal() as session:
            if args.candidates_command == "filter":
                result = filter_candidate_event(
                    session,
                    normalized_event_id=args.normalized_event_id,
                )
                return _print_json(candidate_filter_result_to_dict(result))
            if args.candidates_command == "filter-pending":
                results = filter_pending_normalized_events(session, limit=args.limit)
                return _print_json(
                    [candidate_filter_result_to_dict(result) for result in results]
                )
            if args.candidates_command == "list":
                candidates = list_candidate_events(
                    session,
                    event_type=args.event_type or None,
                    limit=args.limit,
                )
                return _print_json(
                    [candidate_event_to_dict(candidate) for candidate in candidates]
                )

    if args.command == "ai":
        from stock_news.ai import (
            ai_assessment_to_dict,
            assess_candidate_event,
            assess_pending_candidate_events,
            assessment_result_to_dict,
            list_ai_assessments,
        )
        from stock_news.db import SessionLocal

        with SessionLocal() as session:
            if args.ai_command == "assess":
                result = assess_candidate_event(
                    session,
                    candidate_event_id=args.candidate_event_id,
                    provider_name=settings.ai_provider,
                )
                return _print_json(assessment_result_to_dict(result))
            if args.ai_command == "assess-pending":
                results = assess_pending_candidate_events(
                    session, limit=args.limit, provider_name=settings.ai_provider
                )
                return _print_json([assessment_result_to_dict(result) for result in results])
            if args.ai_command == "list":
                assessments = list_ai_assessments(
                    session,
                    event_type=args.event_type or None,
                    limit=args.limit,
                )
                return _print_json(
                    [ai_assessment_to_dict(assessment) for assessment in assessments]
                )

    if args.command == "decisions":
        from stock_news.db import SessionLocal
        from stock_news.decisions import (
            decide_ai_assessment,
            decide_pending_ai_assessments,
            decision_result_to_dict,
            list_push_decisions,
            push_decision_to_dict,
        )

        with SessionLocal() as session:
            if args.decisions_command == "decide":
                result = decide_ai_assessment(
                    session,
                    ai_assessment_id=args.ai_assessment_id,
                )
                return _print_json(decision_result_to_dict(result))
            if args.decisions_command == "decide-pending":
                results = decide_pending_ai_assessments(session, limit=args.limit)
                return _print_json([decision_result_to_dict(result) for result in results])
            if args.decisions_command == "list":
                decisions = list_push_decisions(
                    session,
                    should_push=_parse_optional_bool(args.should_push),
                    limit=args.limit,
                )
                return _print_json(
                    [push_decision_to_dict(decision) for decision in decisions]
                )

    if args.command == "email":
        from stock_news.db import SessionLocal
        from stock_news.email import (
            email_delivery_to_dict,
            email_preview_to_dict,
            email_send_result_to_dict,
            list_email_deliveries,
            retry_failed_email,
            send_pending_push_emails,
            send_push_email,
            send_test_email,
        )
        from stock_news.models import PushDecision

        with SessionLocal() as session:
            if args.email_command == "preview":
                decision = session.get(PushDecision, args.push_decision_id)
                if decision is None:
                    raise ValueError(f"push decision not found: {args.push_decision_id}")
                return _print_json(email_preview_to_dict(decision))
            if args.email_command == "send":
                result = send_push_email(
                    session,
                    push_decision_id=args.push_decision_id,
                    settings=settings,
                )
                return _print_json(email_send_result_to_dict(result))
            if args.email_command == "test-send":
                decision = session.scalar(
                    select(PushDecision)
                    .where(PushDecision.should_push.is_(True))
                    .order_by(PushDecision.id.desc())
                )
                if decision is None:
                    raise ValueError("no approved push decision found for test email")
                preview = email_preview_to_dict(decision)
                result = send_test_email(
                    settings,
                    recipients=[args.to.strip().lower()],
                    subject=args.subject,
                    body=str(preview["body"]),
                    html_body=str(preview["html_body"]),
                )
                return _print_json(email_send_result_to_dict(result))
            if args.email_command == "send-pending":
                results = send_pending_push_emails(
                    session,
                    settings=settings,
                    limit=args.limit,
                )
                return _print_json([email_send_result_to_dict(result) for result in results])
            if args.email_command == "retry":
                result = retry_failed_email(
                    session,
                    email_delivery_id=args.email_delivery_id,
                    settings=settings,
                )
                return _print_json(email_send_result_to_dict(result))
            if args.email_command == "list":
                deliveries = list_email_deliveries(
                    session,
                    status=args.status or None,
                    limit=args.limit,
                )
                return _print_json(
                    [email_delivery_to_dict(delivery) for delivery in deliveries]
                )

    if args.command == "queue":
        from rq import Queue

        from stock_news.jobs import (
            enqueue_assess_candidate_event_job,
            enqueue_decide_ai_assessment_job,
            enqueue_enrich_raw_item_job,
            enqueue_filter_candidate_event_job,
            enqueue_ingest_company_ir_job,
            enqueue_ingest_rss_job,
            enqueue_ingest_sec_edgar_job,
            enqueue_normalize_raw_item_job,
            enqueue_send_push_email_job,
        )
        from stock_news.queues import (
            DEFAULT_QUEUES,
            enqueue_result_to_dict,
            redis_connection,
        )

        if args.queue_command == "status":
            connection = redis_connection(settings)
            queue_names = args.queues or DEFAULT_QUEUES
            payload = []
            for queue_name in queue_names:
                queue = Queue(queue_name, connection=connection)
                payload.append({"queue": queue_name, "count": len(queue)})
            return _print_json(payload)
        if args.queue_command == "enqueue-rss":
            result = enqueue_ingest_rss_job(
                source_name=args.source_name,
                feed_url=args.feed_url,
                limit=args.limit,
            )
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-company-ir":
            result = enqueue_ingest_company_ir_job(limit=args.limit)
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-sec-edgar":
            result = enqueue_ingest_sec_edgar_job(limit=args.limit)
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-enrich":
            result = enqueue_enrich_raw_item_job(raw_item_id=args.raw_item_id)
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-normalize":
            result = enqueue_normalize_raw_item_job(raw_item_id=args.raw_item_id)
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-candidates":
            result = enqueue_filter_candidate_event_job(
                normalized_event_id=args.normalized_event_id
            )
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-ai":
            result = enqueue_assess_candidate_event_job(
                candidate_event_id=args.candidate_event_id
            )
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-decision":
            result = enqueue_decide_ai_assessment_job(ai_assessment_id=args.ai_assessment_id)
            return _print_json(enqueue_result_to_dict(result))
        if args.queue_command == "enqueue-email":
            result = enqueue_send_push_email_job(push_decision_id=args.push_decision_id)
            return _print_json(enqueue_result_to_dict(result))

    if args.command == "scheduler":
        from stock_news.scheduler import run_loop, run_once, scheduler_result_to_dict

        if args.scheduler_command == "run-once":
            result = run_once(
                company_ir_limit=args.company_ir_limit,
                sec_limit=args.sec_limit,
            )
            return _print_json(scheduler_result_to_dict(result))
        if args.scheduler_command == "loop":
            run_loop(
                interval_seconds=args.interval_seconds,
                company_ir_limit=args.company_ir_limit,
                sec_limit=args.sec_limit,
            )
            return 0

    if args.command == "monitor":
        from stock_news.db import SessionLocal
        from stock_news.monitoring import monitoring_summary

        with SessionLocal() as session:
            if args.monitor_command == "summary":
                return _print_json(monitoring_summary(session, settings))

    if args.command == "pipeline":
        from stock_news.db import SessionLocal
        from stock_news.tracing import list_traces, trace_to_dict

        with SessionLocal() as session:
            if args.pipeline_command == "traces":
                traces = list_traces(
                    session,
                    status=args.status or None,
                    task_name=args.task_name or None,
                    limit=args.limit,
                )
                return _print_json([trace_to_dict(trace) for trace in traces])

    if args.command == "dead-letter":
        from stock_news.db import SessionLocal
        from stock_news.jobs import ignore_dead_letter, replay_dead_letter
        from stock_news.tracing import dead_letter_to_dict, list_dead_letters

        with SessionLocal() as session:
            if args.dead_letter_command == "list":
                dead_letters = list_dead_letters(
                    session,
                    status=args.status or None,
                    limit=args.limit,
                )
                return _print_json(
                    [dead_letter_to_dict(dead_letter) for dead_letter in dead_letters]
                )
            if args.dead_letter_command == "replay":
                return _print_json(
                    replay_dead_letter(session, dead_letter_id=args.dead_letter_id)
                )
            if args.dead_letter_command == "ignore":
                return _print_json(
                    ignore_dead_letter(session, dead_letter_id=args.dead_letter_id)
                )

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
