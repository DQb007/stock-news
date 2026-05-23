from __future__ import annotations

from stock_news.admin_audit import redact_sensitive


def test_redact_sensitive_nested_values() -> None:
    payload = {
        "email": "admin@example.com",
        "password": "plain",
        "nested": {
            "token": "abc",
            "smtp_password": "smtp-secret",
            "safe": "value",
        },
        "items": [{"api_key": "key"}, {"name": "visible"}],
    }

    redacted = redact_sensitive(payload)

    assert redacted["email"] == "admin@example.com"
    assert redacted["password"] == "***"
    assert redacted["nested"]["token"] == "***"
    assert redacted["nested"]["smtp_password"] == "***"
    assert redacted["nested"]["safe"] == "value"
    assert redacted["items"][0]["api_key"] == "***"
    assert redacted["items"][1]["name"] == "visible"
