from __future__ import annotations

import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage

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


def build_email_body(decision: PushDecision) -> str:
    assessment, candidate, event, raw_item = _event_context(decision)
    source = raw_item.source
    event_time = event.event_time.isoformat(sep=" ") if event.event_time else "未知"
    risk_note = assessment.cn_risk_note or "无额外风险提示。"
    event_type = EVENT_TYPE_CN.get(assessment.event_type, assessment.event_type)
    evidence_matches = (candidate.evidence_json or {}).get("matches", [])
    evidence_count = len(evidence_matches) if isinstance(evidence_matches, list) else 0
    summary = (
        f"{event.ticker} 出现{event_type}事件。系统已结合来源可信等级、"
        "正文质量、规则证据和评分阈值完成校验。"
    )
    bullish_reason = (
        f"该事件命中{event_type}规则，规则基础分为 {candidate.rule_score}/100，"
        f"共识别到 {evidence_count} 条关键证据；"
        f"综合利好强度为 {assessment.bullish_score}/100。"
    )
    return "\n".join(
        [
            f"股票：{event.ticker}（{event.company_name}）",
            f"事件类型：{event_type}",
            f"事件时间：{event_time}",
            f"利好强度：{assessment.bullish_score}/100",
            f"可信度：{assessment.confidence_score}/100",
            f"决策结果：{decision.decision_reason}",
            "",
            "中文摘要：",
            summary,
            "",
            "利好理由：",
            bullish_reason,
            "",
            "风险提示：",
            risk_note,
            "",
            "证据摘要：",
            (
                f"系统命中 {evidence_count} 条关键证据，"
                f"来源可信等级为 {source.trust_level}/100，"
                f"正文质量为 {raw_item.content_quality_score or 0}/100。"
            ),
            "",
            "来源信息：",
            f"来源名称：{source.name}",
            f"来源可信等级：{source.trust_level}/100",
            f"正文质量：{raw_item.content_quality_score or 0}/100",
            "",
            "原文：",
            event.normalized_title,
            event.event_url,
        ]
    )


def email_preview_to_dict(decision: PushDecision) -> dict[str, object]:
    return {
        "push_decision_id": decision.id,
        "subject": build_email_subject(decision),
        "body": build_email_body(decision),
    }


def _get_or_create_delivery(
    session: Session, decision: PushDecision, settings: Settings
) -> EmailDelivery:
    existing = decision.email_delivery
    if existing is not None:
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


def _send_smtp(settings: Settings, recipients: list[str], subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from
    message["To"] = ", ".join(recipients)
    message.set_content(body, subtype="plain", charset="utf-8")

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
        _send_smtp(settings, recipients, delivery.subject, delivery.body_snapshot)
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
