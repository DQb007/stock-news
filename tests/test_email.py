from __future__ import annotations

from stock_news.config import Settings
from stock_news.email import build_email_body, resolve_recipients
from stock_news.models import (
    AIAssessment,
    CandidateEvent,
    EmailRecipient,
    NewsSource,
    NormalizedEvent,
    PushDecision,
    RawItem,
)


def test_email_body_keeps_explanatory_content_chinese() -> None:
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
    decision = PushDecision(
        ai_assessment=assessment,
        should_push=True,
        decision_reason="达到超级利好推送阈值",
        threshold_snapshot_json={},
    )

    body = build_email_body(decision)

    assert "事件类型：重大合同或关键客户" in body
    assert "系统命中 1 条关键证据" in body
    assert "major multi-year contract" not in body
    assert "规则：" not in body
    assert "模型版本" not in body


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
