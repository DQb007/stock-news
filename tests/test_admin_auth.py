from __future__ import annotations

from fastapi import HTTPException

from stock_news.admin_auth import (
    CurrentAdminUser,
    create_signed_admin_session,
    hash_password,
    load_signed_admin_session,
    permissions_for_role,
    require_permission,
    verify_password,
)
from stock_news.config import Settings


class _User:
    id = 7
    email = "admin@example.com"
    role = "admin"


def _settings(secret: str = "test-session-secret") -> Settings:
    return Settings(
        app_name="stock-news",
        app_env="test",
        log_level="INFO",
        admin_session_secret=secret,
        mysql_host="127.0.0.1",
        mysql_port=3306,
        mysql_database="stock_news",
        mysql_user="stock_news",
        mysql_password="",
        mysql_charset="utf8mb4",
        redis_host="127.0.0.1",
        redis_port=6379,
        redis_db=0,
        redis_password=None,
        smtp_host="",
        smtp_port=587,
        smtp_username="",
        smtp_password="",
        smtp_from="",
        smtp_recipients="",
        smtp_recipient_group="internal-team",
        smtp_use_tls=True,
        ai_provider="",
        ai_model="",
        ai_api_key="",
        news_max_age_hours=24,
    )


def test_hash_password_verifies_and_uses_pbkdf2() -> None:
    password_hash = hash_password("secret-password")

    assert password_hash.startswith("pbkdf2_sha256:")
    assert verify_password("secret-password", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_permissions_for_roles_are_cumulative() -> None:
    assert permissions_for_role("viewer") == ["read"]
    assert "source:set_enabled" in permissions_for_role("operator")
    assert "config:write" in permissions_for_role("admin")
    assert "admin_users:write" in permissions_for_role("admin")


def test_require_permission_rejects_missing_permission() -> None:
    dependency = require_permission("config:write")
    user = CurrentAdminUser(
        id=1,
        email="viewer@example.com",
        role="viewer",
        permissions=["read"],
    )

    try:
        dependency(user)
    except HTTPException as exc:
        assert exc.status_code == 403
        assert exc.detail == "权限不足"
    else:
        raise AssertionError("expected HTTPException")


def test_require_permission_returns_authorized_user() -> None:
    dependency = require_permission("config:write")
    user = CurrentAdminUser(
        id=1,
        email="admin@example.com",
        role="admin",
        permissions=["read", "config:write"],
    )

    assert dependency(user) == user


def test_signed_admin_session_round_trips() -> None:
    settings = _settings()
    token = create_signed_admin_session(user=_User(), settings=settings)

    payload = load_signed_admin_session(token=token, settings=settings)

    assert payload is not None
    assert payload["user_id"] == 7


def test_signed_admin_session_rejects_wrong_secret() -> None:
    token = create_signed_admin_session(user=_User(), settings=_settings("one-secret"))

    assert load_signed_admin_session(token=token, settings=_settings("other-secret")) is None


def test_signed_admin_session_rejects_expired_token() -> None:
    token = create_signed_admin_session(user=_User(), settings=_settings(), ttl_seconds=-1)

    assert load_signed_admin_session(token=token, settings=_settings()) is None
