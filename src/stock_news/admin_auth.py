from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import Depends, HTTPException, Request, Response, status
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.config import Settings, get_settings
from stock_news.db import get_session
from stock_news.models import AdminUser
from stock_news.queues import redis_connection

ADMIN_ROLES = {"viewer", "operator", "admin"}
SESSION_COOKIE_NAME = "stock_news_admin_session"
SIGNED_SESSION_COOKIE_NAME = "stock_news_admin_identity"
SESSION_TTL_SECONDS = 12 * 60 * 60
_PASSWORD_ALGORITHM = "pbkdf2_sha256"
_PASSWORD_ITERATIONS = 260_000

ROLE_PERMISSIONS = {
    "viewer": [
        "read",
    ],
    "operator": [
        "read",
        "email:retry",
        "dead_letter:replay",
        "dead_letter:ignore",
        "scheduler:run",
        "source:set_enabled",
    ],
    "admin": [
        "read",
        "email:retry",
        "dead_letter:replay",
        "dead_letter:ignore",
        "scheduler:run",
        "source:set_enabled",
        "config:write",
        "admin_users:write",
    ],
}
SESSION_DEPENDENCY = Depends(get_session)


class SessionStore(Protocol):
    def get(self, key: str) -> str | bytes | None: ...

    def setex(self, key: str, ttl_seconds: int, value: str) -> object: ...

    def delete(self, key: str) -> object: ...


@dataclass(frozen=True)
class CurrentAdminUser:
    id: int
    email: str
    role: str
    permissions: list[str]


def normalize_admin_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise ValueError(f"invalid admin email: {email}")
    return normalized


def validate_admin_role(role: str) -> str:
    normalized = role.strip().lower()
    if normalized not in ADMIN_ROLES:
        raise ValueError(f"invalid admin role: {role}")
    return normalized


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("password is required")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
    )
    return ":".join(
        [
            _PASSWORD_ALGORITHM,
            str(_PASSWORD_ITERATIONS),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations_raw, salt_raw, digest_raw = password_hash.split(":", 3)
        if algorithm != _PASSWORD_ALGORITHM:
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_raw.encode("ascii"))
        expected = base64.b64decode(digest_raw.encode("ascii"))
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def permissions_for_role(role: str) -> list[str]:
    return list(ROLE_PERMISSIONS[validate_admin_role(role)])


def admin_user_to_dict(user: AdminUser) -> dict[str, object]:
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "enabled": user.enabled,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


def current_admin_to_dict(user: CurrentAdminUser) -> dict[str, object]:
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "permissions": user.permissions,
    }


def create_admin_user(
    session: Session,
    *,
    email: str,
    password: str,
    role: str,
    enabled: bool = True,
) -> AdminUser:
    normalized_email = normalize_admin_email(email)
    normalized_role = validate_admin_role(role)
    existing = session.scalar(select(AdminUser).where(AdminUser.email == normalized_email))
    if existing is not None:
        raise ValueError(f"admin user already exists: {normalized_email}")

    user = AdminUser(
        email=normalized_email,
        password_hash=hash_password(password),
        role=normalized_role,
        enabled=enabled,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def list_admin_users(session: Session) -> list[AdminUser]:
    return list(session.scalars(select(AdminUser).order_by(AdminUser.email)))


def get_admin_user_by_email(session: Session, *, email: str) -> AdminUser | None:
    return session.scalar(select(AdminUser).where(AdminUser.email == normalize_admin_email(email)))


def set_admin_user_enabled(session: Session, *, email: str, enabled: bool) -> AdminUser:
    user = get_admin_user_by_email(session, email=email)
    if user is None:
        raise ValueError(f"admin user not found: {normalize_admin_email(email)}")
    user.enabled = enabled
    session.commit()
    session.refresh(user)
    return user


def set_admin_user_role(session: Session, *, email: str, role: str) -> AdminUser:
    user = get_admin_user_by_email(session, email=email)
    if user is None:
        raise ValueError(f"admin user not found: {normalize_admin_email(email)}")
    user.role = validate_admin_role(role)
    session.commit()
    session.refresh(user)
    return user


def reset_admin_user_password(session: Session, *, email: str, password: str) -> AdminUser:
    user = get_admin_user_by_email(session, email=email)
    if user is None:
        raise ValueError(f"admin user not found: {normalize_admin_email(email)}")
    user.password_hash = hash_password(password)
    session.commit()
    session.refresh(user)
    return user


def update_current_admin_profile(
    session: Session,
    *,
    user_id: int,
    current_password: str,
    email: str | None = None,
    new_password: str | None = None,
) -> AdminUser:
    user = session.get(AdminUser, user_id)
    if user is None or not user.enabled:
        raise ValueError("admin user not found")
    if not verify_password(current_password, user.password_hash):
        raise ValueError("current password is incorrect")

    next_email = normalize_admin_email(email) if email else user.email
    if next_email != user.email:
        existing = session.scalar(select(AdminUser).where(AdminUser.email == next_email))
        if existing is not None and existing.id != user.id:
            raise ValueError(f"admin user already exists: {next_email}")
        user.email = next_email
    if new_password:
        user.password_hash = hash_password(new_password)

    session.commit()
    session.refresh(user)
    return user


def authenticate_admin_user(session: Session, *, email: str, password: str) -> AdminUser | None:
    try:
        normalized_email = normalize_admin_email(email)
    except ValueError:
        return None
    user = session.scalar(select(AdminUser).where(AdminUser.email == normalized_email))
    if user is None or not user.enabled:
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    session.refresh(user)
    return user


def session_key(session_id: str) -> str:
    return f"stock-news:admin-session:{session_id}"


def redis_session_store(settings: Settings | None = None) -> Redis:
    return redis_connection(settings or get_settings())


def create_admin_session(
    store: SessionStore,
    *,
    user: AdminUser,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    session_id = secrets.token_urlsafe(32)
    payload = json.dumps(
        {
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "created_at": datetime.now(UTC).isoformat(),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    store.setex(session_key(session_id), ttl_seconds, payload)
    return session_id


def delete_admin_session(store: SessionStore, *, session_id: str | None) -> None:
    if session_id:
        store.delete(session_key(session_id))


def load_admin_session(store: SessionStore, *, session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    raw = store.get(session_key(session_id))
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def _base64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _base64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


def _session_signature(payload_raw: str, *, settings: Settings) -> str:
    digest = hmac.new(
        settings.admin_session_secret.encode("utf-8"),
        payload_raw.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _base64url_encode(digest)


def create_signed_admin_session(
    *,
    user: AdminUser,
    settings: Settings,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    return create_signed_admin_session_for_user_id(
        user_id=user.id,
        settings=settings,
        ttl_seconds=ttl_seconds,
    )


def create_signed_admin_session_for_user_id(
    *,
    user_id: int,
    settings: Settings,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    now = int(time.time())
    payload_raw = _base64url_encode(
        json.dumps(
            {
                "user_id": user_id,
                "created_at": now,
                "expires_at": now + ttl_seconds,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    return f"{payload_raw}.{_session_signature(payload_raw, settings=settings)}"


def load_signed_admin_session(
    *,
    token: str | None,
    settings: Settings,
) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    payload_raw, signature = token.split(".", 1)
    expected_signature = _session_signature(payload_raw, settings=settings)
    if not hmac.compare_digest(signature, expected_signature):
        return None
    try:
        payload = json.loads(_base64url_decode(payload_raw).decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    expires_at = payload.get("expires_at")
    if not isinstance(expires_at, int) or expires_at <= int(time.time()):
        return None
    return payload


def current_user_from_session_payload(
    session: Session, payload: dict[str, Any] | None
) -> CurrentAdminUser | None:
    if not payload:
        return None
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        return None
    user = session.get(AdminUser, user_id)
    if user is None or not user.enabled:
        return None
    return CurrentAdminUser(
        id=user.id,
        email=user.email,
        role=user.role,
        permissions=permissions_for_role(user.role),
    )


def set_session_cookie(response: Response, session_id: str, *, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        session_id,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/admin",
    )


def set_signed_session_cookie(response: Response, *, user: AdminUser, settings: Settings) -> None:
    set_signed_session_cookie_for_user_id(response, user_id=user.id, settings=settings)


def set_signed_session_cookie_for_user_id(
    response: Response,
    *,
    user_id: int,
    settings: Settings,
) -> None:
    response.set_cookie(
        SIGNED_SESSION_COOKIE_NAME,
        create_signed_admin_session_for_user_id(user_id=user_id, settings=settings),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/admin",
    )


def clear_session_cookie(response: Response, *, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/admin",
    )
    response.delete_cookie(
        SIGNED_SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/admin",
    )


def get_current_admin_user(
    request: Request,
    response: Response,
    session: Session = SESSION_DEPENDENCY,
) -> CurrentAdminUser:
    settings = get_settings()
    payload = load_signed_admin_session(
        token=request.cookies.get(SIGNED_SESSION_COOKIE_NAME),
        settings=settings,
    )
    if payload is None:
        store = redis_session_store(settings)
        try:
            payload = load_admin_session(
                store, session_id=request.cookies.get(SESSION_COOKIE_NAME)
            )
        except RedisError:
            payload = None
    current_user = current_user_from_session_payload(session, payload)
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或会话已过期",
        )
    if not request.cookies.get(SIGNED_SESSION_COOKIE_NAME):
        set_signed_session_cookie_for_user_id(
            response,
            user_id=current_user.id,
            settings=settings,
        )
    return current_user


CURRENT_ADMIN_DEPENDENCY = Depends(get_current_admin_user)


def require_permission(permission: str):
    def dependency(
        current_user: CurrentAdminUser = CURRENT_ADMIN_DEPENDENCY,
    ) -> CurrentAdminUser:
        if permission not in current_user.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足",
            )
        return current_user

    return dependency
