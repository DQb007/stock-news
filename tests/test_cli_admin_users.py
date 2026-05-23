from __future__ import annotations

import json

from stock_news import cli


class _AdminUserSession:
    def __init__(self) -> None:
        self.user = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def scalar(self, _statement):
        return None

    def add(self, value) -> None:
        self.user = value
        if getattr(value, "id", None) is None:
            value.id = 1

    def commit(self) -> None:
        return None

    def refresh(self, value) -> None:
        if getattr(value, "id", None) is None:
            value.id = 1


def test_admin_users_create_cli_outputs_redacted_user(monkeypatch, capsys) -> None:
    import stock_news.db

    session = _AdminUserSession()
    monkeypatch.setattr(stock_news.db, "SessionLocal", lambda: session)

    code = cli.main(
        [
            "admin-users",
            "create",
            "--email",
            "ADMIN@Example.COM",
            "--password",
            "secret-password",
            "--role",
            "admin",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["email"] == "admin@example.com"
    assert payload["role"] == "admin"
    assert payload["enabled"] is True
    assert "password_hash" not in payload
