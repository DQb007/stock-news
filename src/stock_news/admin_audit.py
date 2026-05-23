from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from stock_news.admin_auth import CurrentAdminUser
from stock_news.models import AdminAuditLog

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "new_password",
    "token",
    "session",
    "session_id",
    "api_key",
    "ai_api_key",
    "smtp_password",
    "authorization",
    "cookie",
}


def redact_sensitive(value: Any) -> Any:
    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, child in value.items():
            key_text = str(key)
            if key_text.lower() in SENSITIVE_KEYS:
                redacted[key_text] = "***"
            else:
                redacted[key_text] = redact_sensitive(child)
        return redacted
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    return value


def write_admin_audit_log(
    session: Session,
    *,
    actor: CurrentAdminUser | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    method: str | None = None,
    path: str | None = None,
    request_ip: str | None = None,
    status: str,
    before_json: Any = None,
    after_json: Any = None,
    error_message: str | None = None,
) -> AdminAuditLog:
    log = AdminAuditLog(
        actor_user_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        actor_role=actor.role if actor else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        method=method,
        path=path,
        request_ip=request_ip,
        status=status,
        before_json=redact_sensitive(before_json),
        after_json=redact_sensitive(after_json),
        error_message=error_message,
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def audit_log_to_dict(log: AdminAuditLog) -> dict[str, object]:
    return {
        "id": log.id,
        "actor_user_id": log.actor_user_id,
        "actor_email": log.actor_email,
        "actor_role": log.actor_role,
        "action": log.action,
        "resource_type": log.resource_type,
        "resource_id": log.resource_id,
        "method": log.method,
        "path": log.path,
        "request_ip": log.request_ip,
        "status": log.status,
        "before_json": log.before_json,
        "after_json": log.after_json,
        "error_message": log.error_message,
        "created_at": log.created_at.isoformat() if log.created_at else None,
    }
