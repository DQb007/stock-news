from __future__ import annotations

from types import SimpleNamespace

import pytest

from stock_news import web_admin
from stock_news.admin_auth import CurrentAdminUser, hash_password
from stock_news.models import (
    AdminUser,
    CandidateEvent,
    DeadLetterJob,
    EmailDelivery,
    WatchlistSymbol,
)

ADMIN_USER = CurrentAdminUser(
    id=1,
    email="admin@example.com",
    role="admin",
    permissions=[
        "read",
        "config:write",
        "source:set_enabled",
        "scheduler:run",
        "admin_users:write",
    ],
)


REQUEST = SimpleNamespace(
    method="POST",
    url=SimpleNamespace(path="/admin/api/test"),
    client=SimpleNamespace(host="127.0.0.1"),
)


class _ScalarRows:
    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)


class _SummarySession:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def scalar(self, _statement):
        return 0


class _SymbolSession:
    def __init__(self) -> None:
        self.symbol = WatchlistSymbol(
            id=1,
            ticker="AAPL",
            company_name="Apple Inc.",
            aliases=["Apple"],
            sector="Technology",
            enabled=True,
            priority_weight=100,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def scalars(self, _statement):
        return _ScalarRows([self.symbol])


class _ResourceSession:
    def __init__(self) -> None:
        self.audit_logs = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def scalar(self, _statement):
        return None

    def scalars(self, _statement):
        return _ScalarRows([])

    def get(self, model, item_id):
        return None

    def add(self, value) -> None:
        if getattr(value, "id", None) is None:
            value.id = 1
        if value.__class__.__name__ == "AdminAuditLog":
            self.audit_logs.append(value)

    def commit(self) -> None:
        return None

    def refresh(self, value) -> None:
        if getattr(value, "id", None) is None:
            value.id = 1

    def rollback(self) -> None:
        return None


class _FailingAuditSession(_ResourceSession):
    def scalar(self, _statement):
        raise ValueError("database write failed")


class _CandidateSession(_ResourceSession):
    def __init__(self) -> None:
        super().__init__()
        self.candidate = CandidateEvent(
            id=7,
            normalized_event_id=3,
            event_type="MAJOR_CONTRACT_OR_CUSTOMER",
            rule_id="major_contract",
            rule_score=95,
            evidence_json={"matches": ["major contract"]},
        )

    def scalars(self, _statement):
        return _ScalarRows([self.candidate])

    def get(self, model, item_id):
        if model is CandidateEvent and item_id == 7:
            return self.candidate
        return None


class _FailureSession(_ResourceSession):
    def __init__(self) -> None:
        super().__init__()
        self.dead_letter = DeadLetterJob(
            id=2,
            failed_job_id="job-2",
            failed_queue="email.send",
            task_name="send_push_email",
            status="open",
            exc_type="RuntimeError",
            exc_message="smtp failed",
            payload_json={"push_decision_id": 9},
        )
        self.email = EmailDelivery(
            id=3,
            push_decision_id=9,
            recipient_group="internal-team",
            recipient_snapshot_json=["ops@example.com"],
            subject="subject",
            status="failed",
            failure_reason="smtp failed",
            retry_count=1,
        )

    def scalars(self, _statement):
        return _ScalarRows([self.dead_letter])


class _AdminUserSession(_ResourceSession):
    def __init__(self) -> None:
        super().__init__()
        self.user = None

    def add(self, value) -> None:
        super().add(value)
        if isinstance(value, AdminUser):
            self.user = value


class _ProfileSession(_ResourceSession):
    def __init__(self) -> None:
        super().__init__()
        self.user = AdminUser(
            id=ADMIN_USER.id,
            email=ADMIN_USER.email,
            password_hash=hash_password("current-password"),
            role=ADMIN_USER.role,
            enabled=True,
        )

    def get(self, model, item_id):
        if model is AdminUser and item_id == ADMIN_USER.id:
            return self.user
        return None

    def scalar(self, _statement):
        return None


def test_admin_summary_uses_counts(monkeypatch) -> None:
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _SummarySession())

    summary = web_admin.admin_summary(ADMIN_USER)

    assert summary["watchlist_symbols"] == 0
    assert summary["approved_pushes"] == 0
    assert summary["failed_emails"] == 0


def test_api_symbols_lists_watchlist(monkeypatch) -> None:
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _SymbolSession())

    rows = web_admin.api_symbols(_current_user=ADMIN_USER)

    assert rows[0]["ticker"] == "AAPL"
    assert rows[0]["company_name"] == "Apple Inc."


def test_api_upsert_source_accepts_json_config(monkeypatch) -> None:
    resource_session = _ResourceSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: resource_session)

    row = web_admin.api_upsert_source(
        web_admin.SourcePayload(
            name="custom-rss",
            source_type="rss",
            trust_level=60,
            fetch_interval_seconds=300,
            enabled=True,
            config_json={"feed_url": "https://example.com/feed.xml"},
        ),
        REQUEST,
        ADMIN_USER,
    )

    assert row["name"] == "custom-rss"
    assert row["config_json"] == {"feed_url": "https://example.com/feed.xml"}
    assert resource_session.audit_logs[0].action == "source.upsert"
    assert resource_session.audit_logs[0].status == "succeeded"


def test_api_upsert_recipient_normalizes_email(monkeypatch) -> None:
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _ResourceSession())

    row = web_admin.api_upsert_recipient(
        web_admin.RecipientPayload(email="USER@Example.COM", recipient_group="internal-team"),
        REQUEST,
        ADMIN_USER,
    )

    assert row["email"] == "user@example.com"


def test_api_upsert_symbol_normalizes_ticker(monkeypatch) -> None:
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _ResourceSession())

    row = web_admin.api_upsert_symbol(
        web_admin.SymbolPayload(ticker="aapl", company_name="Apple Inc.", aliases="Apple"),
        REQUEST,
        ADMIN_USER,
    )

    assert row["ticker"] == "AAPL"
    assert row["aliases"] == ["Apple"]


def test_audited_write_records_failure(monkeypatch) -> None:
    resource_session = _FailingAuditSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: resource_session)

    with pytest.raises(ValueError, match="database write failed"):
        web_admin.api_upsert_symbol(
            web_admin.SymbolPayload(ticker="aapl", company_name="Apple Inc."),
            REQUEST,
            ADMIN_USER,
        )

    assert resource_session.audit_logs[0].action == "symbol.upsert"
    assert resource_session.audit_logs[0].status == "failed"
    assert resource_session.audit_logs[0].error_message == "database write failed"


def test_candidate_list_and_detail_support_phase2_api(monkeypatch) -> None:
    session = _CandidateSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: session)

    rows = web_admin.api_candidates(limit=10, offset=5, _current_user=ADMIN_USER)
    detail = web_admin.api_candidate_detail(7, _current_user=ADMIN_USER)

    assert rows[0]["id"] == 7
    assert detail["event_type"] == "MAJOR_CONTRACT_OR_CUSTOMER"


def test_dashboard_recent_failures_returns_sections(monkeypatch) -> None:
    session = _FailureSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: session)
    monkeypatch.setattr(web_admin, "list_traces", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        web_admin,
        "list_dead_letters",
        lambda *args, **kwargs: [session.dead_letter],
    )
    monkeypatch.setattr(
        web_admin,
        "list_email_deliveries",
        lambda *args, **kwargs: [session.email],
    )

    payload = web_admin.api_dashboard_recent_failures(_current_user=ADMIN_USER)

    assert payload["pipeline_traces"] == []
    assert payload["dead_letters"][0]["failed_job_id"] == "job-2"
    assert payload["email_deliveries"][0]["status"] == "failed"


def test_admin_user_create_is_audited(monkeypatch) -> None:
    session = _AdminUserSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: session)

    row = web_admin.api_create_admin_user(
        web_admin.AdminUserPayload(
            email="OPS@Example.COM",
            password="secret-password",
            role="operator",
        ),
        REQUEST,
        ADMIN_USER,
    )

    assert row["email"] == "ops@example.com"
    assert row["role"] == "operator"
    assert "password_hash" not in row
    assert session.audit_logs[0].action == "admin_user.create"


def test_admin_login_uses_signed_cookie_without_redis_session_write(monkeypatch) -> None:
    user = AdminUser(
        id=5,
        email="admin@example.com",
        password_hash="hash",
        role="admin",
        enabled=True,
    )
    cookies: dict[str, str] = {}
    response = SimpleNamespace(
        set_cookie=lambda key, value, **_kwargs: cookies.setdefault(key, value),
    )
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _ResourceSession())
    monkeypatch.setattr(web_admin, "authenticate_admin_user", lambda *_args, **_kwargs: user)

    payload = web_admin.api_admin_login(
        web_admin.LoginPayload(email="admin@example.com", password="secret"),
        response,  # type: ignore[arg-type]
    )

    assert payload["email"] == "admin@example.com"
    assert "stock_news_admin_identity" in cookies
    assert "stock_news_admin_session" not in cookies


def test_admin_profile_update_changes_current_user_email_and_cookie(monkeypatch) -> None:
    session = _ProfileSession()
    cookies: dict[str, str] = {}
    response = SimpleNamespace(
        set_cookie=lambda key, value, **_kwargs: cookies.setdefault(key, value),
    )
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: session)

    payload = web_admin.api_admin_update_profile(
        web_admin.AdminProfilePayload(
            email="NEW@Example.COM",
            current_password="current-password",
        ),
        REQUEST,
        response,  # type: ignore[arg-type]
        ADMIN_USER,
    )

    assert payload["email"] == "new@example.com"
    assert session.user.email == "new@example.com"
    assert session.audit_logs[0].action == "auth.profile_update"
    assert "stock_news_admin_identity" in cookies


def test_admin_profile_update_rejects_wrong_current_password(monkeypatch) -> None:
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: _ProfileSession())
    response = SimpleNamespace(set_cookie=lambda *_args, **_kwargs: None)

    with pytest.raises(web_admin.HTTPException) as exc:
        web_admin.api_admin_update_profile(
            web_admin.AdminProfilePayload(
                email="new@example.com",
                current_password="wrong-password",
            ),
            REQUEST,
            response,  # type: ignore[arg-type]
            ADMIN_USER,
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "当前密码错误"


def test_scheduler_run_once_is_audited(monkeypatch) -> None:
    session = _ResourceSession()
    monkeypatch.setattr(web_admin, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        web_admin,
        "run_once",
        lambda **_kwargs: SimpleNamespace(
            jobs=[{"status": "queued", "queue": "ingest.fetch"}]
        ),
        raising=False,
    )
    monkeypatch.setattr(
        web_admin,
        "scheduler_result_to_dict",
        lambda result: {"jobs": result.jobs},
    )

    payload = web_admin.api_scheduler_run_once(
        web_admin.SchedulerRunPayload(company_ir_limit=2, sec_limit=1),
        REQUEST,
        ADMIN_USER,
    )

    assert payload["jobs"][0]["status"] == "queued"
    assert session.audit_logs[0].action == "scheduler.run_once"
