from __future__ import annotations

import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.ai import EVENT_TYPE_CN
from stock_news.config import Settings
from stock_news.models import EmailDelivery, EmailRecipient, PushDecision


@dataclass(frozen=True)
class EmailSendResult:
    push_decision_id: int
    email_delivery_id: int | None
    status: str
    reason: str


def email_send_result_to_dict(result: EmailSendResult) -> dict[str, object]:
    return {
        "push_decision_id": result.push_decision_id,
        "email_delivery_id": result.email_delivery_id,
        "status": result.status,
        "reason": result.reason,
    }


def email_delivery_to_dict(delivery: EmailDelivery) -> dict[str, object]:
    return {
        "id": delivery.id,
        "push_decision_id": delivery.push_decision_id,
        "recipient_group": delivery.recipient_group,
        "recipient_snapshot": delivery.recipient_snapshot_json or [],
        "subject": delivery.subject,
        "status": delivery.status,
        "failure_reason": delivery.failure_reason,
        "retry_count": delivery.retry_count,
        "sent_at": delivery.sent_at.isoformat() if delivery.sent_at else None,
        "created_at": delivery.created_at.isoformat() if delivery.created_at else None,
        "updated_at": delivery.updated_at.isoformat() if delivery.updated_at else None,
    }


def _settings_recipients(settings: Settings) -> list[str]:
    return [
        recipient.strip().lower()
        for recipient in settings.smtp_recipients.split(",")
        if recipient.strip()
    ]


def resolve_recipients(session: Session, settings: Settings) -> list[str]:
    db_recipients = list(
        session.scalars(
            select(EmailRecipient.email)
            .where(EmailRecipient.enabled.is_(True))
            .where(EmailRecipient.recipient_group == settings.smtp_recipient_group)
            .order_by(EmailRecipient.email)
        )
    )
    if db_recipients:
        return db_recipients
    return _settings_recipients(settings)


def _event_context(decision: PushDecision) -> tuple[object, object, object, object]:
    assessment = decision.ai_assessment
    candidate = assessment.candidate_event
    event = candidate.normalized_event
    raw_item = event.raw_item
    return assessment, candidate, event, raw_item


def build_email_subject(decision: PushDecision) -> str:
    assessment, _, event, _ = _event_context(decision)
    return f"【超级利好】{event.ticker} - {assessment.cn_title}"


def _email_view_model(decision: PushDecision) -> dict[str, object]:
    assessment, candidate, event, raw_item = _event_context(decision)
    source = raw_item.source
    event_time = event.event_time.isoformat(sep=" ") if event.event_time else "未知"
    risk_note = assessment.cn_risk_note or "无额外风险提示。"
    event_type = EVENT_TYPE_CN.get(assessment.event_type, assessment.event_type)
    evidence_matches = (candidate.evidence_json or {}).get("matches", [])
    evidence_count = len(evidence_matches) if isinstance(evidence_matches, list) else 0
    content_quality = raw_item.content_quality_score or 0

    summary = (
        f"{event.ticker} 出现{event_type}事件。系统已结合来源可信等级、正文质量、"
        "规则证据和评分阈值完成校验。"
    )
    bullish_reason = (
        f"该事件命中{event_type}规则，规则基础分为 {candidate.rule_score}/100，"
        f"共识别到 {evidence_count} 条关键证据；综合利好强度为 {assessment.bullish_score}/100。"
    )
    evidence_summary = (
        f"系统命中 {evidence_count} 条关键证据，来源可信等级为 {source.trust_level}/100，"
        f"正文质量为 {content_quality}/100。"
    )

    return {
        "ticker": event.ticker,
        "company_name": event.company_name,
        "event_type": event_type,
        "event_time": event_time,
        "bullish_score": assessment.bullish_score,
        "confidence_score": assessment.confidence_score,
        "decision_reason": decision.decision_reason,
        "summary": summary,
        "bullish_reason": bullish_reason,
        "risk_note": risk_note,
        "evidence_summary": evidence_summary,
        "source_name": source.name,
        "source_trust": source.trust_level,
        "content_quality": content_quality,
        "original_title": event.normalized_title,
        "event_url": event.event_url,
    }


def build_email_body(decision: PushDecision) -> str:
    view = _email_view_model(decision)
    return "\n".join(
        [
            f"股票：{view['ticker']}（{view['company_name']}）",
            f"事件类型：{view['event_type']}",
            f"事件时间：{view['event_time']}",
            f"利好强度：{view['bullish_score']}/100",
            f"可信度：{view['confidence_score']}/100",
            f"决策结果：{view['decision_reason']}",
            "",
            "中文摘要：",
            str(view["summary"]),
            "",
            "利好理由：",
            str(view["bullish_reason"]),
            "",
            "风险提示：",
            str(view["risk_note"]),
            "",
            "证据摘要：",
            str(view["evidence_summary"]),
            "",
            "来源信息：",
            f"来源名称：{view['source_name']}",
            f"来源可信等级：{view['source_trust']}/100",
            f"正文质量：{view['content_quality']}/100",
            "",
            "原文：",
            str(view["original_title"]),
            str(view["event_url"]),
        ]
    )


def _score_color(score: object) -> str:
    value = int(score)
    if value >= 95:
        return "#10b981"
    if value >= 90:
        return "#f59e0b"
    return "#64748b"


def _metric_card(label: str, value: object, suffix: str = "/100") -> str:
    color = _score_color(value) if isinstance(value, int) else "#0f172a"
    return f"""
      <td style="width:50%;padding:6px;">
        <div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;padding:16px;">
          <div style="font-size:12px;color:#64748b;line-height:18px;">{escape(label)}</div>
          <div style="font-size:26px;line-height:34px;font-weight:800;color:{color};">
            {escape(str(value))}
            <span style="font-size:13px;color:#94a3b8;font-weight:600;">{escape(suffix)}</span>
          </div>
        </div>
      </td>
    """


def _section(title: str, body: object) -> str:
    return f"""
      <tr>
        <td style="padding:0 28px 18px;">
          <div style="background:#ffffff;border:1px solid #e2e8f0;
            border-radius:16px;padding:18px 20px;">
            <div style="font-size:14px;font-weight:800;color:#0f172a;
              margin-bottom:8px;">{escape(title)}</div>
            <div style="font-size:14px;line-height:23px;color:#334155;">
              {escape(str(body))}
            </div>
          </div>
        </td>
      </tr>
    """


def build_email_html_body(decision: PushDecision) -> str:
    view = _email_view_model(decision)
    ticker = escape(str(view["ticker"]))
    company_name = escape(str(view["company_name"]))
    event_type = escape(str(view["event_type"]))
    decision_reason = escape(str(view["decision_reason"]))
    title = escape(str(view["original_title"]))
    event_url = escape(str(view["event_url"]), quote=True)
    source_name = escape(str(view["source_name"]))
    event_time = escape(str(view["event_time"]))
    bullish_score = escape(str(view["bullish_score"]))

    return f"""<!doctype html>
<html lang="zh-CN">
  <body style="margin:0;padding:0;background:#eef2f7;
    font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',
    Arial,sans-serif;">
    <div style="display:none;max-height:0;overflow:hidden;color:transparent;">
      {ticker} 出现超级利好，利好强度 {bullish_score}/100。
    </div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
      style="background:#eef2f7;padding:24px 0;">
      <tr>
        <td align="center" style="padding:0 12px;">
          <table role="presentation" width="640" cellspacing="0" cellpadding="0"
            style="max-width:640px;width:100%;background:#f8fafc;border-radius:22px;
              overflow:hidden;border:1px solid #dbe3ee;">
            <tr>
              <td style="background:#0f172a;padding:28px;">
                <div style="font-size:12px;line-height:18px;color:#93c5fd;
                  font-weight:800;letter-spacing:1px;">SUPER BULLISH ALERT</div>
                <div style="font-size:30px;line-height:38px;color:#ffffff;
                  font-weight:900;margin-top:8px;">超级利好预警</div>
                <div style="font-size:15px;line-height:23px;color:#cbd5e1;
                  margin-top:10px;">{ticker}（{company_name}） · {event_type}</div>
                <div style="display:inline-block;margin-top:16px;background:#dcfce7;
                  color:#166534;border-radius:999px;padding:7px 12px;font-size:13px;
                  font-weight:800;">{decision_reason}</div>
              </td>
            </tr>
            <tr>
              <td style="padding:18px 22px 10px;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                  <tr>
                    {_metric_card("利好强度", view["bullish_score"])}
                    {_metric_card("可信度", view["confidence_score"])}
                  </tr>
                  <tr>
                    {_metric_card("来源可信等级", view["source_trust"])}
                    {_metric_card("正文质量", view["content_quality"])}
                  </tr>
                </table>
              </td>
            </tr>
            {_section("中文摘要", view["summary"])}
            {_section("利好理由", view["bullish_reason"])}
            {_section("风险提示", view["risk_note"])}
            {_section("证据摘要", view["evidence_summary"])}
            <tr>
              <td style="padding:0 28px 28px;">
                <div style="background:#ffffff;border:1px solid #e2e8f0;
                  border-radius:16px;padding:18px 20px;">
                  <div style="font-size:14px;font-weight:800;color:#0f172a;
                    margin-bottom:8px;">原文来源</div>
                  <div style="font-size:13px;line-height:21px;color:#475569;
                    margin-bottom:16px;">{title}</div>
                  <a href="{event_url}" style="display:inline-block;background:#2563eb;
                    color:#ffffff;text-decoration:none;border-radius:10px;
                    padding:11px 16px;font-size:14px;font-weight:800;">查看原文</a>
                  <div style="font-size:12px;line-height:18px;color:#94a3b8;
                    margin-top:14px;">来源：{source_name} · 事件时间：{event_time}</div>
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""


def email_preview_to_dict(decision: PushDecision) -> dict[str, object]:
    return {
        "push_decision_id": decision.id,
        "subject": build_email_subject(decision),
        "body": build_email_body(decision),
        "html_body": build_email_html_body(decision),
    }


def _get_or_create_delivery(
    session: Session, decision: PushDecision, settings: Settings
) -> EmailDelivery:
    existing = session.scalar(
        select(EmailDelivery).where(EmailDelivery.push_decision_id == decision.id)
    )
    if existing is not None:
        if existing.status == "sent":
            return existing
        existing.recipient_group = settings.smtp_recipient_group
        existing.subject = build_email_subject(decision)
        existing.body_snapshot = build_email_body(decision)
        return existing

    delivery = EmailDelivery(
        push_decision_id=decision.id,
        recipient_group=settings.smtp_recipient_group,
        recipient_snapshot_json=[],
        subject=build_email_subject(decision),
        body_snapshot=build_email_body(decision),
        status="pending",
        failure_reason=None,
        retry_count=0,
    )
    session.add(delivery)
    session.flush()
    return delivery


def _mark_failed(session: Session, delivery: EmailDelivery, reason: str) -> EmailSendResult:
    delivery.status = "failed"
    delivery.failure_reason = reason[:1000]
    delivery.retry_count = (delivery.retry_count or 0) + 1
    session.commit()
    session.refresh(delivery)
    return EmailSendResult(
        push_decision_id=delivery.push_decision_id,
        email_delivery_id=delivery.id,
        status="failed",
        reason=delivery.failure_reason or reason,
    )


def build_email_message(
    settings: Settings, recipients: list[str], subject: str, body: str, html_body: str
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from
    message["To"] = ", ".join(recipients)
    message.set_content(body, subtype="plain", charset="utf-8")
    message.add_alternative(html_body, subtype="html", charset="utf-8")
    return message


def send_test_email(
    settings: Settings,
    *,
    recipients: list[str],
    subject: str,
    body: str,
    html_body: str,
) -> EmailSendResult:
    missing = []
    if not settings.smtp_host:
        missing.append("SMTP_HOST")
    if not settings.smtp_from:
        missing.append("SMTP_FROM")
    if not recipients:
        missing.append("recipients")
    if missing:
        return EmailSendResult(
            push_decision_id=0,
            email_delivery_id=None,
            status="failed",
            reason=f"缺少邮件配置：{', '.join(missing)}",
        )

    try:
        _send_smtp(settings, recipients, subject, body, html_body)
    except Exception as exc:  # noqa: BLE001
        return EmailSendResult(
            push_decision_id=0,
            email_delivery_id=None,
            status="failed",
            reason=f"SMTP 发送失败：{exc}",
        )
    return EmailSendResult(
        push_decision_id=0,
        email_delivery_id=None,
        status="sent",
        reason="test email sent",
    )


def _send_smtp(
    settings: Settings, recipients: list[str], subject: str, body: str, html_body: str
) -> None:
    message = build_email_message(settings, recipients, subject, body, html_body)
    smtp_class = (
        smtplib.SMTP_SSL
        if settings.smtp_use_tls and settings.smtp_port == 465
        else smtplib.SMTP
    )
    with smtp_class(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_use_tls and settings.smtp_port != 465:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def send_push_email(
    session: Session, *, push_decision_id: int, settings: Settings
) -> EmailSendResult:
    decision = session.get(PushDecision, push_decision_id)
    if decision is None:
        raise ValueError(f"push decision not found: {push_decision_id}")
    if not decision.should_push:
        return EmailSendResult(decision.id, None, "skipped", "push decision is not approved")

    delivery = _get_or_create_delivery(session, decision, settings)
    if delivery.status == "sent":
        return EmailSendResult(decision.id, delivery.id, "skipped", "email already sent")

    recipients = resolve_recipients(session, settings)
    delivery.recipient_snapshot_json = recipients
    missing = []
    if not settings.smtp_host:
        missing.append("SMTP_HOST")
    if not settings.smtp_from:
        missing.append("SMTP_FROM")
    if not recipients:
        missing.append("email_recipients 或 SMTP_RECIPIENTS")
    if missing:
        return _mark_failed(session, delivery, f"缺少邮件配置：{', '.join(missing)}")

    try:
        _send_smtp(
            settings,
            recipients,
            delivery.subject,
            delivery.body_snapshot,
            build_email_html_body(decision),
        )
    except Exception as exc:  # noqa: BLE001 - SMTP errors should be recorded, not raised.
        return _mark_failed(session, delivery, f"SMTP 发送失败：{exc}")

    delivery.status = "sent"
    delivery.failure_reason = None
    delivery.sent_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    session.refresh(delivery)
    return EmailSendResult(decision.id, delivery.id, "sent", "email sent")


def send_pending_push_emails(
    session: Session, *, settings: Settings, limit: int = 20
) -> list[EmailSendResult]:
    delivered_subquery = select(EmailDelivery.push_decision_id).where(
        EmailDelivery.status == "sent"
    )
    decisions = list(
        session.scalars(
            select(PushDecision)
            .where(PushDecision.should_push.is_(True))
            .where(PushDecision.id.not_in(delivered_subquery))
            .order_by(PushDecision.decided_at)
            .limit(limit)
        )
    )
    return [
        send_push_email(session, push_decision_id=decision.id, settings=settings)
        for decision in decisions
    ]


def retry_failed_email(
    session: Session, *, email_delivery_id: int, settings: Settings
) -> EmailSendResult:
    delivery = session.get(EmailDelivery, email_delivery_id)
    if delivery is None:
        raise ValueError(f"email delivery not found: {email_delivery_id}")
    return send_push_email(session, push_decision_id=delivery.push_decision_id, settings=settings)


def list_email_deliveries(
    session: Session, *, status: str | None = None, limit: int = 20
) -> list[EmailDelivery]:
    stmt = select(EmailDelivery).order_by(EmailDelivery.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(EmailDelivery.status == status)
    return list(session.scalars(stmt))
