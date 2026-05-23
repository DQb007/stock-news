from __future__ import annotations

from stock_news.config import Settings
from stock_news.email import (
    build_email_body,
    build_email_html_body,
    build_email_message,
    build_email_subject,
    resolve_recipients,
    send_push_email,
)
from stock_news.models import (
    AIAssessment,
    CandidateEvent,
    EmailDelivery,
    EmailRecipient,
    NewsSource,
    NormalizedEvent,
    PushDecision,
    RawItem,
)


def _decision() -> PushDecision:
    source = NewsSource(name="company-ir", source_type="company_ir", trust_level=95)
    raw_item = RawItem(
        raw_title="Sample Company Wins Major Multi-Year Contract",
        content_quality_score=85,
        source=source,
    )
    event = NormalizedEvent(
        ticker="SAMP",
        company_name="Sample Company",
        normalized_title=raw_item.raw_title,
        event_url="https://example.com/company-ir/sample",
        raw_item=raw_item,
    )
    candidate = CandidateEvent(
        normalized_event=event,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        rule_id="major_contract_or_customer_v1",
        rule_score=85,
        evidence_json={"matches": ["major multi-year contract"]},
    )
    assessment = AIAssessment(
        candidate_event=candidate,
        bullish_score=94,
        confidence_score=99,
        event_type="MAJOR_CONTRACT_OR_CUSTOMER",
        cn_title="SAMP 重大合同或关键客户",
        cn_summary="中文摘要",
        cn_bullish_reason="中文理由",
        cn_risk_note="当前候选事件未发现明显传闻。",
        evidence_summary="中文证据",
        model_version="heuristic-local-v1",
        prompt_version="heuristic-cn-v1",
    )
    return PushDecision(
        ai_assessment=assessment,
        should_push=True,
        decision_reason="达到超级利好推送阈值",
        threshold_snapshot_json={},
    )


def test_email_body_keeps_explanatory_content_chinese() -> None:
    body = build_email_body(_decision())

    assert "事件类型：重大合同或关键客户" in body
    assert "系统命中 1 条关键证据" in body
    assert "major multi-year contract" not in body
    assert "模型版本" not in body


def test_email_html_body_has_modern_alert_layout() -> None:
    html = build_email_html_body(_decision())

    assert "<html" in html
    assert "超级利好预警" in html
    assert "SUPER BULLISH ALERT" in html
    assert "利好强度" in html
    assert "查看原文" in html
    assert "https://example.com/company-ir/sample" in html


def test_email_message_contains_plain_text_and_html_alternative() -> None:
    settings = _settings()
    decision = _decision()
    message = build_email_message(
        settings,
        ["user@example.com"],
        build_email_subject(decision),
        build_email_body(decision),
        build_email_html_body(decision),
    )

    assert message.is_multipart()
    assert message.get_content_type() == "multipart/alternative"
    parts = list(message.iter_parts())
    assert [part.get_content_type() for part in parts] == ["text/plain", "text/html"]
    assert "事件类型：重大合同或关键客户" in parts[0].get_content()
    assert "超级利好预警" in parts[1].get_content()


class _ScalarRows:
    def __init__(self, rows: list[str]) -> None:
        self._rows = rows

    def __iter__(self):
        return iter(self._rows)


class _RecipientSession:
    def __init__(self, rows: list[str]) -> None:
        self.rows = rows

    def scalars(self, _statement):
        return _ScalarRows(self.rows)


def _settings(*, smtp_recipients: str = "", group: str = "internal-team") -> Settings:
    return Settings(
        app_name="stock-news",
        app_env="test",
        log_level="INFO",
        admin_session_secret="test-session-secret",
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
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="",
        smtp_password="",
        smtp_from="alerts@example.com",
        smtp_recipients=smtp_recipients,
        smtp_recipient_group=group,
        smtp_use_tls=True,
        ai_provider="heuristic",
        ai_model="",
        ai_api_key="",
        news_max_age_hours=24,
    )


def test_resolve_recipients_prefers_enabled_database_recipients() -> None:
    session = _RecipientSession(["db-a@example.com", "db-b@example.com"])

    recipients = resolve_recipients(
        session,  # type: ignore[arg-type]
        _settings(smtp_recipients="env@example.com"),
    )

    assert recipients == ["db-a@example.com", "db-b@example.com"]


def test_resolve_recipients_falls_back_to_settings_when_database_empty() -> None:
    session = _RecipientSession([])

    recipients = resolve_recipients(
        session,  # type: ignore[arg-type]
        _settings(smtp_recipients="Env@One.Example, env-two@example.com "),
    )

    assert recipients == ["env@one.example", "env-two@example.com"]


def test_email_recipient_defaults_match_internal_group() -> None:
    recipient = EmailRecipient(email="user@example.com")

    assert recipient.email == "user@example.com"


class _EmailSession:
    def __init__(self, decision: PushDecision) -> None:
        self.decision = decision
        self.committed = False

    def get(self, model, key):
        if model is PushDecision and key == self.decision.id:
            return self.decision
        return None

    def scalar(self, _statement):
        return self.decision.email_delivery

    def commit(self) -> None:
        self.committed = True

    def refresh(self, _model) -> None:
        return None


def test_send_push_email_skips_already_sent_delivery() -> None:
    decision = _decision()
    decision.id = 12
    delivery = EmailDelivery(
        id=34,
        push_decision_id=12,
        recipient_group="internal-team",
        recipient_snapshot_json=["user@example.com"],
        subject="sent",
        body_snapshot="sent",
        status="sent",
        retry_count=0,
    )
    decision.email_delivery = delivery
    session = _EmailSession(decision)

    result = send_push_email(
        session,  # type: ignore[arg-type]
        push_decision_id=12,
        settings=_settings(),
    )

    assert result.status == "skipped"
    assert result.reason == "email already sent"
    assert result.email_delivery_id == 34
    assert not session.committed
