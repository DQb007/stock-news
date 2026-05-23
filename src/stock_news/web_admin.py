from __future__ import annotations

# ruff: noqa: E501
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from stock_news.admin import (
    delete_recipient,
    delete_source,
    delete_symbol,
    list_recipients,
    list_sources,
    list_symbols,
    recipient_to_dict,
    set_recipient_enabled,
    set_source_enabled,
    set_symbol_enabled,
    source_to_dict,
    symbol_to_dict,
    upsert_recipient,
    upsert_source,
    upsert_symbol,
)
from stock_news.admin_audit import write_admin_audit_log
from stock_news.admin_auth import (
    SESSION_COOKIE_NAME,
    CurrentAdminUser,
    admin_user_to_dict,
    authenticate_admin_user,
    clear_session_cookie,
    create_admin_user,
    current_admin_to_dict,
    get_current_admin_user,
    list_admin_users,
    permissions_for_role,
    redis_session_store,
    require_permission,
    reset_admin_user_password,
    set_admin_user_enabled,
    set_admin_user_role,
    set_signed_session_cookie,
    update_current_admin_profile,
)
from stock_news.ai import ai_assessment_to_dict
from stock_news.config import get_settings
from stock_news.db import SessionLocal
from stock_news.decisions import push_decision_to_dict
from stock_news.email import (
    email_delivery_to_dict,
    email_send_result_to_dict,
    list_email_deliveries,
    retry_failed_email,
)
from stock_news.jobs import ignore_dead_letter, replay_dead_letter
from stock_news.models import (
    AdminAuditLog,
    AdminUser,
    AIAssessment,
    CandidateEvent,
    DeadLetterJob,
    EmailDelivery,
    PipelineTrace,
    PushDecision,
    WatchlistSymbol,
)
from stock_news.monitoring import monitoring_summary
from stock_news.rules import candidate_event_to_dict
from stock_news.scheduler import run_once, scheduler_result_to_dict
from stock_news.tracing import (
    dead_letter_to_dict,
    list_dead_letters,
    list_traces,
    trace_to_dict,
)

router = APIRouter(prefix="/admin", tags=["admin"])
READ_ADMIN = Depends(get_current_admin_user)
CONFIG_WRITE_ADMIN = Depends(require_permission("config:write"))
SOURCE_SET_ENABLED_ADMIN = Depends(require_permission("source:set_enabled"))
SCHEDULER_RUN_ADMIN = Depends(require_permission("scheduler:run"))
ADMIN_USERS_WRITE_ADMIN = Depends(require_permission("admin_users:write"))
EMAIL_RETRY_ADMIN = Depends(require_permission("email:retry"))
DEAD_LETTER_REPLAY_ADMIN = Depends(require_permission("dead_letter:replay"))
DEAD_LETTER_IGNORE_ADMIN = Depends(require_permission("dead_letter:ignore"))


class SymbolPayload(BaseModel):
    ticker: str
    company_name: str
    aliases: str = ""
    sector: str = ""
    priority_weight: int = 100
    enabled: bool = True


class SourcePayload(BaseModel):
    name: str
    source_type: str
    trust_level: int = Field(ge=0, le=100)
    fetch_interval_seconds: int = Field(gt=0)
    enabled: bool = True
    config_json: dict[str, Any] = Field(default_factory=dict)


class RecipientPayload(BaseModel):
    email: str
    name: str = ""
    recipient_group: str = "internal-team"
    enabled: bool = True
    notes: str = ""


class EnabledPayload(BaseModel):
    enabled: bool


class LoginPayload(BaseModel):
    email: str
    password: str


class AdminUserPayload(BaseModel):
    email: str
    password: str
    role: str = "viewer"
    enabled: bool = True


class AdminUserRolePayload(BaseModel):
    role: str


class AdminUserPasswordPayload(BaseModel):
    password: str


class AdminProfilePayload(BaseModel):
    email: str | None = None
    current_password: str
    new_password: str | None = None


class SchedulerRunPayload(BaseModel):
    company_ir_limit: int = Field(default=20, ge=1, le=200)
    sec_limit: int = Field(default=5, ge=1, le=200)


def _bool_filter(value: str | None) -> bool | None:
    if value in {None, "", "all"}:
        return None
    if value == "true":
        return True
    if value == "false":
        return False
    raise HTTPException(status_code=400, detail="enabled must be all, true, or false")


def _json_response(payload: object) -> object:
    return payload


def _limit_offset(limit: int, offset: int) -> tuple[int, int]:
    return min(max(limit, 1), 200), max(offset, 0)


def _get_or_404(session, model: type, item_id: int):
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found")
    return item


def _request_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _write_audited(
    *,
    request: Request,
    actor: CurrentAdminUser,
    action: str,
    resource_type: str,
    resource_id: str | None,
    operation,
) -> object:
    with SessionLocal() as session:
        try:
            result = operation(session)
        except Exception as exc:
            session.rollback()
            write_admin_audit_log(
                session,
                actor=actor,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                method=request.method,
                path=request.url.path,
                request_ip=_request_ip(request),
                status="failed",
                error_message=str(exc),
            )
            raise
        write_admin_audit_log(
            session,
            actor=actor,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            method=request.method,
            path=request.url.path,
            request_ip=_request_ip(request),
            status="succeeded",
            after_json=result,
        )
        return result


@router.post("/api/auth/login")
def api_admin_login(payload: LoginPayload, response: Response) -> object:
    settings = get_settings()
    with SessionLocal() as session:
        user = authenticate_admin_user(
            session,
            email=payload.email,
            password=payload.password,
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="邮箱或密码错误",
        )
        set_signed_session_cookie(response, user=user, settings=settings)
        return current_admin_to_dict(
            CurrentAdminUser(
                id=user.id,
                email=user.email,
                role=user.role,
                permissions=permissions_for_role(user.role),
            )
        )


@router.post("/api/auth/logout")
def api_admin_logout(
    request: Request,
    response: Response,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    settings = get_settings()
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    store = redis_session_store(settings)
    if session_id:
        store.delete(f"stock-news:admin-session:{session_id}")
    clear_session_cookie(response, settings=settings)
    return {"ok": True}


@router.get("/api/auth/me")
def api_admin_me(current_user: CurrentAdminUser = READ_ADMIN) -> object:
    return current_admin_to_dict(current_user)


@router.patch("/api/auth/profile")
def api_admin_update_profile(
    payload: AdminProfilePayload,
    request: Request,
    response: Response,
    current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    settings = get_settings()

    def operation(session):
        try:
            user = update_current_admin_profile(
                session,
                user_id=current_user.id,
                current_password=payload.current_password,
                email=payload.email,
                new_password=payload.new_password,
            )
        except ValueError as exc:
            detail = str(exc)
            if detail == "current password is incorrect":
                raise HTTPException(status_code=400, detail="当前密码错误") from exc
            if detail.startswith("admin user already exists"):
                raise HTTPException(status_code=400, detail="邮箱已被占用") from exc
            raise HTTPException(status_code=400, detail="资料更新失败") from exc
        return current_admin_to_dict(
            CurrentAdminUser(
                id=user.id,
                email=user.email,
                role=user.role,
                permissions=permissions_for_role(user.role),
            )
        )

    result = _write_audited(
        request=request,
        actor=current_user,
        action="auth.profile_update",
        resource_type="admin_user",
        resource_id=str(current_user.id),
        operation=operation,
    )
    with SessionLocal() as session:
        user = session.get(AdminUser, current_user.id)
        if user is not None:
            set_signed_session_cookie(response, user=user, settings=settings)
    return result


@router.get("/api/summary")
def admin_summary(_current_user: CurrentAdminUser = READ_ADMIN) -> object:
    with SessionLocal() as session:
        approved = (
            session.scalar(
                select(func.count())
                .select_from(PushDecision)
                .where(PushDecision.should_push.is_(True))
            )
            or 0
        )
        failed_emails = (
            session.scalar(
                select(func.count())
                .select_from(EmailDelivery)
                .where(EmailDelivery.status == "failed")
            )
            or 0
        )
        return {
            "watchlist_symbols": _count(session, WatchlistSymbol),
            "candidate_events": _count(session, CandidateEvent),
            "ai_assessments": _count(session, AIAssessment),
            "approved_pushes": int(approved),
            "failed_emails": int(failed_emails),
        }


@router.get("/api/dashboard/summary")
def api_dashboard_summary(
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return monitoring_summary(session, get_settings())


@router.get("/api/dashboard/recent-failures")
def api_dashboard_recent_failures(
    limit: int = 10,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, _ = _limit_offset(limit, 0)
    with SessionLocal() as session:
        failed_traces = list_traces(session, status="failed", limit=limit)
        open_dead_letters = list_dead_letters(session, status="open", limit=limit)
        failed_emails = list_email_deliveries(session, status="failed", limit=limit)
        return {
            "pipeline_traces": [trace_to_dict(trace) for trace in failed_traces],
            "dead_letters": [dead_letter_to_dict(item) for item in open_dead_letters],
            "email_deliveries": [email_delivery_to_dict(item) for item in failed_emails],
        }


@router.post("/api/scheduler/run-once")
def api_scheduler_run_once(
    payload: SchedulerRunPayload,
    request: Request,
    current_user: CurrentAdminUser = SCHEDULER_RUN_ADMIN,
) -> object:
    def operation(_session):
        result = run_once(
            company_ir_limit=payload.company_ir_limit,
            sec_limit=payload.sec_limit,
        )
        return scheduler_result_to_dict(result)

    return _write_audited(
        request=request,
        actor=current_user,
        action="scheduler.run_once",
        resource_type="scheduler",
        resource_id="default",
        operation=operation,
    )


@router.get("/api/admin-users")
def api_admin_users(
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return [admin_user_to_dict(user) for user in list_admin_users(session)]


@router.post("/api/admin-users")
def api_create_admin_user(
    payload: AdminUserPayload,
    request: Request,
    current_user: CurrentAdminUser = ADMIN_USERS_WRITE_ADMIN,
) -> object:
    def operation(session):
        user = create_admin_user(
            session,
            email=payload.email,
            password=payload.password,
            role=payload.role,
            enabled=payload.enabled,
        )
        return admin_user_to_dict(user)

    return _write_audited(
        request=request,
        actor=current_user,
        action="admin_user.create",
        resource_type="admin_user",
        resource_id=payload.email.strip().lower(),
        operation=operation,
    )


@router.patch("/api/admin-users/{email}/enabled")
def api_set_admin_user_enabled(
    email: str,
    payload: EnabledPayload,
    request: Request,
    current_user: CurrentAdminUser = ADMIN_USERS_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="admin_user.set_enabled",
        resource_type="admin_user",
        resource_id=email.strip().lower(),
        operation=lambda session: admin_user_to_dict(
            set_admin_user_enabled(session, email=email, enabled=payload.enabled)
        ),
    )


@router.patch("/api/admin-users/{email}/role")
def api_set_admin_user_role(
    email: str,
    payload: AdminUserRolePayload,
    request: Request,
    current_user: CurrentAdminUser = ADMIN_USERS_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="admin_user.set_role",
        resource_type="admin_user",
        resource_id=email.strip().lower(),
        operation=lambda session: admin_user_to_dict(
            set_admin_user_role(session, email=email, role=payload.role)
        ),
    )


@router.post("/api/admin-users/{email}/reset-password")
def api_reset_admin_user_password(
    email: str,
    payload: AdminUserPasswordPayload,
    request: Request,
    current_user: CurrentAdminUser = ADMIN_USERS_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="admin_user.reset_password",
        resource_type="admin_user",
        resource_id=email.strip().lower(),
        operation=lambda session: admin_user_to_dict(
            reset_admin_user_password(session, email=email, password=payload.password)
        ),
    )


@router.get("/api/symbols")
def api_symbols(
    enabled: str = "all",
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return _json_response(
            [symbol_to_dict(symbol) for symbol in list_symbols(session, enabled=_bool_filter(enabled))]
        )


@router.post("/api/symbols")
def api_upsert_symbol(
    payload: SymbolPayload,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    def operation(session):
        symbol = upsert_symbol(
            session,
            ticker=payload.ticker,
            company_name=payload.company_name,
            aliases=payload.aliases,
            sector=payload.sector,
            enabled=payload.enabled,
            priority_weight=payload.priority_weight,
        )
        return symbol_to_dict(symbol)

    return _write_audited(
        request=request,
        actor=current_user,
        action="symbol.upsert",
        resource_type="watchlist_symbol",
        resource_id=payload.ticker.strip().upper(),
        operation=operation,
    )


@router.patch("/api/symbols/{ticker}/enabled")
def api_set_symbol_enabled(
    ticker: str,
    payload: EnabledPayload,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="symbol.set_enabled",
        resource_type="watchlist_symbol",
        resource_id=ticker.strip().upper(),
        operation=lambda session: symbol_to_dict(
            set_symbol_enabled(session, ticker=ticker, enabled=payload.enabled)
        ),
    )


@router.delete("/api/symbols/{ticker}")
def api_delete_symbol(
    ticker: str,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="symbol.delete",
        resource_type="watchlist_symbol",
        resource_id=ticker.strip().upper(),
        operation=lambda session: {"deleted": delete_symbol(session, ticker=ticker)},
    )


@router.get("/api/sources")
def api_sources(
    enabled: str = "all",
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return [source_to_dict(source) for source in list_sources(session, enabled=_bool_filter(enabled))]


@router.post("/api/sources")
def api_upsert_source(
    payload: SourcePayload,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    def operation(session):
        source = upsert_source(
            session,
            name=payload.name,
            source_type=payload.source_type,
            trust_level=payload.trust_level,
            fetch_interval_seconds=payload.fetch_interval_seconds,
            enabled=payload.enabled,
            config_json=payload.config_json,
        )
        return source_to_dict(source)

    return _write_audited(
        request=request,
        actor=current_user,
        action="source.upsert",
        resource_type="news_source",
        resource_id=payload.name.strip(),
        operation=operation,
    )


@router.patch("/api/sources/{name}/enabled")
def api_set_source_enabled(
    name: str,
    payload: EnabledPayload,
    request: Request,
    current_user: CurrentAdminUser = SOURCE_SET_ENABLED_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="source.set_enabled",
        resource_type="news_source",
        resource_id=name.strip(),
        operation=lambda session: source_to_dict(
            set_source_enabled(session, name=name, enabled=payload.enabled)
        ),
    )


@router.delete("/api/sources/{name}")
def api_delete_source(
    name: str,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="source.delete",
        resource_type="news_source",
        resource_id=name.strip(),
        operation=lambda session: {"deleted": delete_source(session, name=name)},
    )


@router.get("/api/recipients")
def api_recipients(
    group: str = "",
    enabled: str = "all",
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return [
            recipient_to_dict(recipient)
            for recipient in list_recipients(
                session,
                recipient_group=group or None,
                enabled=_bool_filter(enabled),
            )
        ]


@router.post("/api/recipients")
def api_upsert_recipient(
    payload: RecipientPayload,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    def operation(session):
        recipient = upsert_recipient(
            session,
            email=payload.email,
            name=payload.name,
            recipient_group=payload.recipient_group,
            enabled=payload.enabled,
            notes=payload.notes,
        )
        return recipient_to_dict(recipient)

    return _write_audited(
        request=request,
        actor=current_user,
        action="recipient.upsert",
        resource_type="email_recipient",
        resource_id=payload.email.strip().lower(),
        operation=operation,
    )


@router.patch("/api/recipients/{email}/enabled")
def api_set_recipient_enabled(
    email: str,
    payload: EnabledPayload,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="recipient.set_enabled",
        resource_type="email_recipient",
        resource_id=email.strip().lower(),
        operation=lambda session: recipient_to_dict(
            set_recipient_enabled(session, email=email, enabled=payload.enabled)
        ),
    )


@router.delete("/api/recipients/{email}")
def api_delete_recipient(
    email: str,
    request: Request,
    current_user: CurrentAdminUser = CONFIG_WRITE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="recipient.delete",
        resource_type="email_recipient",
        resource_id=email.strip().lower(),
        operation=lambda session: {"deleted": delete_recipient(session, email=email)},
    )


@router.get("/api/candidates")
def api_candidates(
    event_type: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(CandidateEvent).order_by(CandidateEvent.created_at.desc())
        if event_type:
            stmt = stmt.where(CandidateEvent.event_type == event_type)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [candidate_event_to_dict(candidate) for candidate in rows]


@router.get("/api/candidates/{candidate_event_id}")
def api_candidate_detail(
    candidate_event_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return candidate_event_to_dict(
            _get_or_404(session, CandidateEvent, candidate_event_id)
        )


@router.get("/api/ai-assessments")
def api_ai_assessments(
    event_type: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(AIAssessment).order_by(AIAssessment.id.desc())
        if event_type:
            stmt = stmt.where(AIAssessment.event_type == event_type)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [ai_assessment_to_dict(assessment) for assessment in rows]


@router.get("/api/ai-assessments/{ai_assessment_id}")
def api_ai_assessment_detail(
    ai_assessment_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return ai_assessment_to_dict(
            _get_or_404(session, AIAssessment, ai_assessment_id)
        )


@router.get("/api/push-decisions")
def api_push_decisions(
    should_push: str = "all",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(PushDecision).order_by(PushDecision.decided_at.desc())
        should_push_value = _bool_filter(should_push)
        if should_push_value is not None:
            stmt = stmt.where(PushDecision.should_push == should_push_value)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [push_decision_to_dict(decision) for decision in rows]


@router.get("/api/push-decisions/{push_decision_id}")
def api_push_decision_detail(
    push_decision_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return push_decision_to_dict(
            _get_or_404(session, PushDecision, push_decision_id)
        )


@router.get("/api/email-deliveries")
def api_email_deliveries(
    status: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(EmailDelivery).order_by(EmailDelivery.created_at.desc())
        if status:
            stmt = stmt.where(EmailDelivery.status == status)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [email_delivery_to_dict(delivery) for delivery in rows]


@router.get("/api/email-deliveries/{email_delivery_id}")
def api_email_delivery_detail(
    email_delivery_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return email_delivery_to_dict(
            _get_or_404(session, EmailDelivery, email_delivery_id)
        )


@router.post("/api/email-deliveries/{email_delivery_id}/retry")
def api_retry_email_delivery(
    email_delivery_id: int,
    request: Request,
    current_user: CurrentAdminUser = EMAIL_RETRY_ADMIN,
) -> object:
    settings = get_settings()
    return _write_audited(
        request=request,
        actor=current_user,
        action="email.retry",
        resource_type="email_delivery",
        resource_id=str(email_delivery_id),
        operation=lambda session: email_send_result_to_dict(
            retry_failed_email(
                session,
                email_delivery_id=email_delivery_id,
                settings=settings,
            )
        ),
    )


@router.get("/api/pipeline/traces")
def api_pipeline_traces(
    status: str = "",
    task_name: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(PipelineTrace).order_by(PipelineTrace.created_at.desc())
        if status:
            stmt = stmt.where(PipelineTrace.status == status)
        if task_name:
            stmt = stmt.where(PipelineTrace.task_name == task_name)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [trace_to_dict(trace) for trace in rows]


@router.get("/api/pipeline/traces/{trace_id}")
def api_pipeline_trace_detail(
    trace_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return trace_to_dict(_get_or_404(session, PipelineTrace, trace_id))


@router.get("/api/dead-letters")
def api_dead_letters(
    status: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(DeadLetterJob).order_by(DeadLetterJob.created_at.desc())
        if status:
            stmt = stmt.where(DeadLetterJob.status == status)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        return [dead_letter_to_dict(dead_letter) for dead_letter in rows]


@router.get("/api/dead-letters/{dead_letter_id}")
def api_dead_letter_detail(
    dead_letter_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    with SessionLocal() as session:
        return dead_letter_to_dict(_get_or_404(session, DeadLetterJob, dead_letter_id))


@router.post("/api/dead-letters/{dead_letter_id}/replay")
def api_replay_dead_letter(
    dead_letter_id: int,
    request: Request,
    current_user: CurrentAdminUser = DEAD_LETTER_REPLAY_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="dead_letter.replay",
        resource_type="dead_letter",
        resource_id=str(dead_letter_id),
        operation=lambda session: replay_dead_letter(session, dead_letter_id=dead_letter_id),
    )


@router.post("/api/dead-letters/{dead_letter_id}/ignore")
def api_ignore_dead_letter(
    dead_letter_id: int,
    request: Request,
    current_user: CurrentAdminUser = DEAD_LETTER_IGNORE_ADMIN,
) -> object:
    return _write_audited(
        request=request,
        actor=current_user,
        action="dead_letter.ignore",
        resource_type="dead_letter",
        resource_id=str(dead_letter_id),
        operation=lambda session: ignore_dead_letter(session, dead_letter_id=dead_letter_id),
    )


@router.get("/api/audit-logs")
def api_audit_logs(
    actor_email: str = "",
    action: str = "",
    resource_type: str = "",
    status: str = "",
    limit: int = 50,
    offset: int = 0,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    limit, offset = _limit_offset(limit, offset)
    with SessionLocal() as session:
        stmt = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc())
        if actor_email:
            stmt = stmt.where(AdminAuditLog.actor_email == actor_email.strip().lower())
        if action:
            stmt = stmt.where(AdminAuditLog.action == action)
        if resource_type:
            stmt = stmt.where(AdminAuditLog.resource_type == resource_type)
        if status:
            stmt = stmt.where(AdminAuditLog.status == status)
        rows = session.scalars(stmt.offset(offset).limit(limit))
        from stock_news.admin_audit import audit_log_to_dict

        return [audit_log_to_dict(log) for log in rows]


@router.get("/api/audit-logs/{audit_log_id}")
def api_audit_log_detail(
    audit_log_id: int,
    _current_user: CurrentAdminUser = READ_ADMIN,
) -> object:
    from stock_news.admin_audit import audit_log_to_dict

    with SessionLocal() as session:
        return audit_log_to_dict(_get_or_404(session, AdminAuditLog, audit_log_id))


def _count(session: object, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


ADMIN_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Stock News Admin</title>
  <style>
    :root {
      --bg: #070a0f;
      --bg-2: #0d121a;
      --panel: #111923;
      --panel-2: #151f2b;
      --panel-3: #0c1118;
      --line: #243142;
      --line-soft: #1a2533;
      --text: #eef4f8;
      --muted: #8190a3;
      --faint: #4f6075;
      --cyan: #27d3bd;
      --cyan-soft: rgba(39, 211, 189, .14);
      --amber: #f4b95f;
      --red: #ff6b5f;
      --green: #49d17d;
      --shadow: 0 24px 70px rgba(0, 0, 0, .42);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      background:
        linear-gradient(90deg, rgba(39, 211, 189, .05) 1px, transparent 1px),
        linear-gradient(0deg, rgba(39, 211, 189, .035) 1px, transparent 1px),
        radial-gradient(circle at 82% -10%, rgba(244, 185, 95, .16), transparent 34%),
        var(--bg);
      background-size: 34px 34px, 34px 34px, auto, auto;
      font-family: "Bahnschrift", "DIN Alternate", "Segoe UI", "Microsoft YaHei", sans-serif;
      letter-spacing: 0;
    }
    .shell {
      display: grid;
      grid-template-columns: 272px minmax(0, 1fr);
      min-height: 100vh;
    }
    aside {
      position: sticky;
      top: 0;
      height: 100vh;
      padding: 22px 18px;
      border-right: 1px solid var(--line);
      background:
        linear-gradient(180deg, rgba(17, 25, 35, .96), rgba(8, 12, 18, .98)),
        var(--panel-3);
    }
    .brand {
      display: grid;
      gap: 8px;
      margin: 0 0 24px;
      padding: 12px 12px 18px;
      border-bottom: 1px solid var(--line-soft);
    }
    .brand-mark {
      width: 42px;
      height: 42px;
      border: 1px solid rgba(39, 211, 189, .55);
      border-radius: 8px;
      display: grid;
      place-items: center;
      color: var(--cyan);
      box-shadow: inset 0 0 18px rgba(39, 211, 189, .12);
      font-weight: 900;
    }
    .brand-title {
      font-size: 20px;
      line-height: 24px;
      font-weight: 900;
      text-transform: uppercase;
    }
    .brand-sub {
      color: var(--muted);
      font-size: 12px;
      line-height: 17px;
    }
    .nav { display: grid; gap: 7px; }
    .nav button {
      position: relative;
      border: 1px solid transparent;
      background: transparent;
      color: #cbd6e2;
      text-align: left;
      border-radius: 8px;
      padding: 11px 12px 11px 40px;
      font: inherit;
      cursor: pointer;
      transition: .16s ease;
    }
    .nav button::before {
      content: attr(data-index);
      position: absolute;
      left: 12px;
      top: 10px;
      color: var(--faint);
      font: 700 11px ui-monospace, Consolas, monospace;
    }
    .nav button:hover {
      border-color: var(--line);
      background: rgba(255, 255, 255, .035);
    }
    .nav button.active {
      border-color: rgba(39, 211, 189, .55);
      background: linear-gradient(90deg, rgba(39, 211, 189, .18), rgba(39, 211, 189, .04));
      color: #ffffff;
      box-shadow: inset 3px 0 0 var(--cyan);
      font-weight: 800;
    }
    main { padding: 22px 24px 34px; min-width: 0; overflow: hidden; }
    .topline {
      min-height: 92px;
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      align-items: center;
      gap: 18px;
      margin-bottom: 18px;
      padding: 18px 20px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: linear-gradient(135deg, rgba(21, 31, 43, .94), rgba(12, 17, 24, .94));
      box-shadow: var(--shadow);
    }
    h1 {
      margin: 0;
      font-size: clamp(24px, 3vw, 36px);
      line-height: 1.05;
      font-weight: 900;
      letter-spacing: .01em;
    }
    .sub { margin-top: 8px; color: var(--muted); font-size: 13px; }
    .terminal-line {
      display: inline-flex;
      gap: 8px;
      align-items: center;
      margin-bottom: 8px;
      color: var(--cyan);
      font: 700 12px ui-monospace, Consolas, monospace;
      text-transform: uppercase;
    }
    .terminal-dot {
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: var(--green);
      box-shadow: 0 0 14px var(--green);
    }
    .summary {
      display: grid;
      grid-template-columns: repeat(5, minmax(132px, 1fr));
      gap: 10px;
      margin-bottom: 16px;
    }
    .metric {
      position: relative;
      overflow: hidden;
      background: linear-gradient(180deg, rgba(21, 31, 43, .96), rgba(14, 21, 30, .96));
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px 14px 13px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, .22);
    }
    .metric::after {
      content: "";
      position: absolute;
      right: 0;
      bottom: 0;
      width: 52px;
      height: 2px;
      background: var(--cyan);
      opacity: .75;
    }
    .metric div:first-child {
      color: var(--muted);
      font: 800 11px ui-monospace, Consolas, monospace;
      text-transform: uppercase;
    }
    .metric div:last-child {
      margin-top: 6px;
      color: #fff;
      font-size: 28px;
      line-height: 32px;
      font-weight: 900;
    }
    input, select, textarea {
      width: 100%;
      min-width: 0;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #080d13;
      color: var(--text);
      padding: 10px 11px;
      font: inherit;
      outline: none;
    }
    input:focus, textarea:focus {
      border-color: rgba(39, 211, 189, .75);
      box-shadow: 0 0 0 3px rgba(39, 211, 189, .11);
    }
    textarea {
      min-height: 126px;
      resize: vertical;
      font-family: ui-monospace, Consolas, monospace;
      font-size: 12px;
      line-height: 18px;
    }
    button.action {
      border: 1px solid rgba(39, 211, 189, .7);
      border-radius: 7px;
      padding: 10px 13px;
      color: #04100e;
      background: linear-gradient(180deg, #54e6d2, #22c5b1);
      font: inherit;
      font-weight: 900;
      cursor: pointer;
      transition: transform .12s ease, filter .12s ease;
    }
    button.action:hover { transform: translateY(-1px); filter: brightness(1.06); }
    button.secondary {
      border-color: var(--line);
      color: #d8e0ea;
      background: #172231;
    }
    button.warn {
      border-color: rgba(255, 107, 95, .7);
      color: #fff;
      background: #7f1d1d;
    }
    button.small { padding: 6px 8px; font-size: 12px; font-weight: 800; }
    .layout {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 390px;
      gap: 14px;
      align-items: start;
    }
    .table-wrap {
      border: 1px solid var(--line);
      background: rgba(17, 25, 35, .88);
      border-radius: 10px;
      overflow: auto;
      box-shadow: var(--shadow);
      max-height: calc(100vh - 244px);
    }
    table { width: 100%; border-collapse: collapse; min-width: 820px; }
    th, td {
      padding: 10px 11px;
      border-bottom: 1px solid var(--line-soft);
      text-align: left;
      vertical-align: top;
    }
    th {
      position: sticky;
      top: 0;
      z-index: 1;
      color: #a7b4c5;
      background: #0a1017;
      font: 900 11px ui-monospace, Consolas, monospace;
      text-transform: uppercase;
    }
    td { color: #d9e2ec; font-size: 13px; line-height: 18px; }
    tr:hover td { background: rgba(39, 211, 189, .055); }
    .form-panel {
      position: sticky;
      top: 22px;
      border: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(21, 31, 43, .98), rgba(12, 17, 24, .98));
      border-radius: 10px;
      padding: 16px;
      box-shadow: var(--shadow);
    }
    .form-panel h2 {
      margin: 0 0 14px;
      font-size: 15px;
      font-weight: 900;
      color: #fff;
      text-transform: uppercase;
    }
    .field { margin-bottom: 10px; }
    .field label {
      display: block;
      color: var(--muted);
      font: 800 11px ui-monospace, Consolas, monospace;
      margin-bottom: 6px;
      text-transform: uppercase;
    }
    .check {
      display: flex;
      gap: 9px;
      align-items: center;
      margin: 12px 0 15px;
      color: #d9e2ec;
      font-size: 13px;
    }
    .check input { width: auto; accent-color: var(--cyan); }
    .badge {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 2px 8px;
      font: 900 11px ui-monospace, Consolas, monospace;
      background: #1a2432;
      color: #b7c4d4;
      text-transform: uppercase;
    }
    .badge.good {
      border-color: rgba(73, 209, 125, .45);
      background: rgba(73, 209, 125, .12);
      color: var(--green);
    }
    .badge.bad {
      border-color: rgba(255, 107, 95, .45);
      background: rgba(255, 107, 95, .12);
      color: var(--red);
    }
    .muted { color: var(--muted); }
    .mono {
      font-family: ui-monospace, Consolas, monospace;
      font-size: 12px;
      color: #b9d9ff;
    }
    .toast {
      position: fixed;
      right: 24px;
      bottom: 24px;
      display: none;
      max-width: 520px;
      border: 1px solid rgba(39, 211, 189, .55);
      background: #08120f;
      color: #eafffb;
      padding: 13px 15px;
      border-radius: 8px;
      box-shadow: 0 18px 44px rgba(0, 0, 0, .45);
      font-weight: 800;
    }
    @media (max-width: 1100px) {
      .shell { grid-template-columns: 1fr; }
      aside { position: relative; height: auto; }
      .nav { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .layout { grid-template-columns: 1fr; }
      .form-panel { position: static; }
      .summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
  </style>
</head>
<body>
  <div class="shell">
    <aside>
      <div class="brand">
        <div class="brand-mark">SN</div>
        <div class="brand-title">Stock News<br>Control</div>
        <div class="brand-sub">US equity event triage and push operations.</div>
      </div>
      <div class="nav" id="nav"></div>
    </aside>
    <main>
      <div class="topline">
        <div>
          <div class="terminal-line"><span class="terminal-dot"></span><span>Live Admin Console</span></div>
          <h1 id="title">管理台</h1>
          <div class="sub" id="subtitle">自选股、新闻源、收件人和推送流水线记录。</div>
        </div>
        <button class="action secondary" onclick="reloadCurrent()">刷新</button>
      </div>
      <section class="summary" id="summary"></section>
      <section id="content"></section>
    </main>
  </div>
  <div class="toast" id="toast"></div>
  <script>
    const views = {
      symbols: {label: "自选股", title: "自选股", kind: "editable"},
      sources: {label: "新闻源", title: "新闻源", kind: "sources"},
      recipients: {label: "收件人", title: "收件人", kind: "recipients"},
      candidates: {label: "候选事件", title: "候选事件", kind: "readonly"},
      ai: {label: "AI 评分", title: "AI 评分", kind: "readonly"},
      decisions: {label: "推送决策", title: "推送决策", kind: "readonly"},
      emails: {label: "邮件记录", title: "邮件记录", kind: "readonly"},
    };
    let current = "symbols";
    let rows = [];

    function esc(value) {
      return String(value ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[c]));
    }
    function badge(value) {
      const yes = value === true || value === "sent" || value === "created";
      const no = value === false || value === "failed";
      return `<span class="badge ${yes ? "good" : no ? "bad" : ""}">${esc(value)}</span>`;
    }
    async function api(path, options = {}) {
      const response = await fetch(path, {
        headers: {"Content-Type": "application/json"},
        ...options
      });
      if (!response.ok) throw new Error(await response.text());
      return response.json();
    }
    function toast(message) {
      const el = document.getElementById("toast");
      el.textContent = message;
      el.style.display = "block";
      setTimeout(() => el.style.display = "none", 2600);
    }
    function setupNav() {
      const nav = document.getElementById("nav");
      nav.innerHTML = Object.entries(views).map(([key, view], index) =>
        `<button data-index="${String(index + 1).padStart(2, "0")}" class="${key === current ? "active" : ""}" onclick="openView('${key}')">${view.label}</button>`
      ).join("");
    }
    async function loadSummary() {
      const data = await api("/admin/api/summary");
      const labels = {
        watchlist_symbols: "Watchlist",
        candidate_events: "Candidates",
        ai_assessments: "AI Scores",
        approved_pushes: "Approved",
        failed_emails: "Failed Mail"
      };
      document.getElementById("summary").innerHTML = Object.entries(labels).map(([key, label]) =>
        `<div class="metric"><div>${label}</div><div>${esc(data[key])}</div></div>`
      ).join("");
    }
    async function openView(key) {
      current = key;
      setupNav();
      document.getElementById("title").textContent = views[key].title;
      await reloadCurrent();
    }
    async function reloadCurrent() {
      await loadSummary();
      if (current === "symbols") return loadSymbols();
      if (current === "sources") return loadSources();
      if (current === "recipients") return loadRecipients();
      if (current === "candidates") return loadReadonly("candidates", "/admin/api/candidates?limit=50");
      if (current === "ai") return loadReadonly("ai", "/admin/api/ai-assessments?limit=50");
      if (current === "decisions") return loadReadonly("decisions", "/admin/api/push-decisions?limit=50");
      if (current === "emails") return loadReadonly("emails", "/admin/api/email-deliveries?limit=50");
    }
    function renderShell(table, form = "") {
      document.getElementById("content").innerHTML = `<div class="layout">${table}${form}</div>`;
    }
    function table(headers, body) {
      return `<div class="table-wrap"><table><thead><tr>${headers.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
    }
    async function loadSymbols() {
      rows = await api("/admin/api/symbols");
      renderShell(table(["Ticker", "公司", "别名", "行业", "权重", "启用", "操作"], rows.map(r => `
        <tr>
          <td class="mono">${esc(r.ticker)}</td><td>${esc(r.company_name)}</td>
          <td>${esc((r.aliases || []).join(", "))}</td><td>${esc(r.sector || "")}</td>
          <td>${esc(r.priority_weight)}</td><td>${badge(r.enabled)}</td>
          <td>
            <button class="action small secondary" onclick='editSymbol(${JSON.stringify(r)})'>编辑</button>
            <button class="action small secondary" onclick="toggleSymbol('${esc(r.ticker)}', ${!r.enabled})">${r.enabled ? "停用" : "启用"}</button>
            <button class="action small warn" onclick="deleteSymbol('${esc(r.ticker)}')">删除</button>
          </td>
        </tr>`).join("")), symbolForm());
    }
    function symbolForm(data = {}) {
      return `<form class="form-panel" onsubmit="saveSymbol(event)">
        <h2>保存自选股</h2>
        ${field("ticker", "Ticker", data.ticker || "")}
        ${field("company_name", "公司名", data.company_name || "")}
        ${field("aliases", "别名，逗号分隔", (data.aliases || []).join ? data.aliases.join(", ") : data.aliases || "")}
        ${field("sector", "行业", data.sector || "")}
        ${field("priority_weight", "优先级权重", data.priority_weight || 100, "number")}
        ${checkbox("enabled", "启用", data.enabled ?? true)}
        <button class="action">保存</button>
      </form>`;
    }
    function editSymbol(data) { renderShell(document.querySelector(".table-wrap").outerHTML, symbolForm(data)); }
    async function saveSymbol(event) {
      event.preventDefault();
      const form = new FormData(event.target);
      const data = Object.fromEntries(form);
      data.enabled = form.get("enabled") === "true";
      data.priority_weight = Number(data.priority_weight || 100);
      await api("/admin/api/symbols", {method: "POST", body: JSON.stringify(data)});
      toast("自选股已保存");
      await loadSymbols();
    }
    async function toggleSymbol(ticker, enabled) {
      await api(`/admin/api/symbols/${encodeURIComponent(ticker)}/enabled`, {method: "PATCH", body: JSON.stringify({enabled})});
      await loadSymbols();
    }
    async function deleteSymbol(ticker) {
      await api(`/admin/api/symbols/${encodeURIComponent(ticker)}`, {method: "DELETE"});
      await loadSymbols();
    }
    async function loadSources() {
      rows = await api("/admin/api/sources");
      renderShell(table(["名称", "类型", "可信度", "间隔", "启用", "配置", "操作"], rows.map(r => `
        <tr>
          <td class="mono">${esc(r.name)}</td><td>${esc(r.source_type)}</td>
          <td>${esc(r.trust_level)}</td><td>${esc(r.fetch_interval_seconds)}s</td>
          <td>${badge(r.enabled)}</td><td class="mono">${esc(JSON.stringify(r.config_json || {}).slice(0, 160))}</td>
          <td>
            <button class="action small secondary" onclick='editSource(${JSON.stringify(r)})'>编辑</button>
            <button class="action small secondary" onclick="toggleSource('${esc(r.name)}', ${!r.enabled})">${r.enabled ? "停用" : "启用"}</button>
            <button class="action small warn" onclick="deleteSource('${esc(r.name)}')">删除</button>
          </td>
        </tr>`).join("")), sourceForm());
    }
    function sourceForm(data = {}) {
      return `<form class="form-panel" onsubmit="saveSource(event)">
        <h2>保存新闻源</h2>
        ${field("name", "名称", data.name || "")}
        ${field("source_type", "类型", data.source_type || "rss")}
        ${field("trust_level", "可信度 0-100", data.trust_level ?? 60, "number")}
        ${field("fetch_interval_seconds", "抓取间隔秒", data.fetch_interval_seconds || 300, "number")}
        <div class="field"><label>配置 JSON</label><textarea name="config_json">${esc(JSON.stringify(data.config_json || {}, null, 2))}</textarea></div>
        ${checkbox("enabled", "启用", data.enabled ?? true)}
        <button class="action">保存</button>
      </form>`;
    }
    function editSource(data) { renderShell(document.querySelector(".table-wrap").outerHTML, sourceForm(data)); }
    async function saveSource(event) {
      event.preventDefault();
      const form = new FormData(event.target);
      const data = Object.fromEntries(form);
      data.enabled = form.get("enabled") === "true";
      data.trust_level = Number(data.trust_level || 0);
      data.fetch_interval_seconds = Number(data.fetch_interval_seconds || 300);
      data.config_json = JSON.parse(data.config_json || "{}");
      await api("/admin/api/sources", {method: "POST", body: JSON.stringify(data)});
      toast("新闻源已保存");
      await loadSources();
    }
    async function toggleSource(name, enabled) {
      await api(`/admin/api/sources/${encodeURIComponent(name)}/enabled`, {method: "PATCH", body: JSON.stringify({enabled})});
      await loadSources();
    }
    async function deleteSource(name) {
      await api(`/admin/api/sources/${encodeURIComponent(name)}`, {method: "DELETE"});
      await loadSources();
    }
    async function loadRecipients() {
      rows = await api("/admin/api/recipients");
      renderShell(table(["邮箱", "姓名", "分组", "启用", "备注", "操作"], rows.map(r => `
        <tr>
          <td class="mono">${esc(r.email)}</td><td>${esc(r.name || "")}</td><td>${esc(r.recipient_group)}</td>
          <td>${badge(r.enabled)}</td><td>${esc(r.notes || "")}</td>
          <td>
            <button class="action small secondary" onclick='editRecipient(${JSON.stringify(r)})'>编辑</button>
            <button class="action small secondary" onclick="toggleRecipient('${esc(r.email)}', ${!r.enabled})">${r.enabled ? "停用" : "启用"}</button>
            <button class="action small warn" onclick="deleteRecipient('${esc(r.email)}')">删除</button>
          </td>
        </tr>`).join("")), recipientForm());
    }
    function recipientForm(data = {}) {
      return `<form class="form-panel" onsubmit="saveRecipient(event)">
        <h2>保存收件人</h2>
        ${field("email", "邮箱", data.email || "")}
        ${field("name", "姓名", data.name || "")}
        ${field("recipient_group", "分组", data.recipient_group || "internal-team")}
        ${field("notes", "备注", data.notes || "")}
        ${checkbox("enabled", "启用", data.enabled ?? true)}
        <button class="action">保存</button>
      </form>`;
    }
    function editRecipient(data) { renderShell(document.querySelector(".table-wrap").outerHTML, recipientForm(data)); }
    async function saveRecipient(event) {
      event.preventDefault();
      const form = new FormData(event.target);
      const data = Object.fromEntries(form);
      data.enabled = form.get("enabled") === "true";
      await api("/admin/api/recipients", {method: "POST", body: JSON.stringify(data)});
      toast("收件人已保存");
      await loadRecipients();
    }
    async function toggleRecipient(email, enabled) {
      await api(`/admin/api/recipients/${encodeURIComponent(email)}/enabled`, {method: "PATCH", body: JSON.stringify({enabled})});
      await loadRecipients();
    }
    async function deleteRecipient(email) {
      await api(`/admin/api/recipients/${encodeURIComponent(email)}`, {method: "DELETE"});
      await loadRecipients();
    }
    async function loadReadonly(kind, url) {
      rows = await api(url);
      const columns = {
        candidates: ["id", "normalized_event_id", "event_type", "rule_score", "created_at"],
        ai: ["id", "candidate_event_id", "event_type", "bullish_score", "confidence_score", "created_at"],
        decisions: ["id", "ticker", "event_type", "should_push", "decision_reason", "decided_at"],
        emails: ["id", "push_decision_id", "subject", "status", "retry_count", "sent_at"]
      }[kind];
      renderShell(table(columns, rows.map(r => `<tr>${columns.map(c => `<td>${c.includes("status") || c === "should_push" ? badge(r[c]) : esc(r[c])}</td>`).join("")}</tr>`).join("")));
    }
    function field(name, label, value = "", type = "text") {
      return `<div class="field"><label>${label}</label><input name="${name}" type="${type}" value="${esc(value)}" /></div>`;
    }
    function checkbox(name, label, checked) {
      return `<label class="check"><input name="${name}" type="checkbox" value="true" ${checked ? "checked" : ""} />${label}</label>`;
    }
    document.addEventListener("submit", event => {
      const checkboxNames = ["enabled"];
      checkboxNames.forEach(name => {
        const el = event.target.querySelector(`[name="${name}"]`);
        if (el && el.type === "checkbox" && !el.checked) {
          const hidden = document.createElement("input");
          hidden.type = "hidden"; hidden.name = name; hidden.value = "false";
          event.target.appendChild(hidden);
        }
      });
    }, true);
    setupNav();
    reloadCurrent().catch(error => toast(error.message));
  </script>
</body>
</html>
"""
