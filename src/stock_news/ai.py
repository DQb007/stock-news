from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.config import get_settings
from stock_news.models import AIAssessment, CandidateEvent, RawItem

PROMPT_VERSION = "heuristic-cn-v1"
MODEL_VERSION = "heuristic-local-v1"
HTTP_PROMPT_VERSION = "http-structured-cn-v1"

EVENT_TYPE_CN = {
    "FDA_APPROVAL_OR_BREAKTHROUGH": "FDA/临床/监管重大成功",
    "EARNINGS_BEAT_AND_RAISE": "财报超预期并上调指引",
    "MAJOR_CONTRACT_OR_CUSTOMER": "重大合同或关键客户",
    "ACQUISITION_OR_BUYOUT_PREMIUM": "并购或高溢价收购",
    "LARGE_BUYBACK_OR_DIVIDEND": "大额回购或特别股息",
    "STRATEGIC_PARTNERSHIP": "战略合作",
    "LEGAL_OR_REGULATORY_WIN": "法律或监管胜利",
}


@dataclass(frozen=True)
class AssessmentOutput:
    bullish_score: int
    confidence_score: int
    event_type: str
    impact_horizon: str
    risk_flags: list[str]
    cn_title: str
    cn_summary: str
    cn_bullish_reason: str
    cn_risk_note: str
    evidence_summary: str
    model_version: str = MODEL_VERSION
    prompt_version: str = PROMPT_VERSION


@dataclass(frozen=True)
class AssessmentResult:
    candidate_event_id: int
    ai_assessment_id: int | None
    status: str
    reason: str


class AssessmentProvider(Protocol):
    def assess(self, candidate: CandidateEvent) -> AssessmentOutput:
        """Return structured assessment output for one candidate event."""


class HeuristicAssessmentProvider:
    def assess(self, candidate: CandidateEvent) -> AssessmentOutput:
        return build_heuristic_assessment(candidate)


class HttpAssessmentProvider:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        fallback: AssessmentProvider | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.model = model or "gpt-5.4"
        self.api_key = api_key
        self.fallback = fallback or HeuristicAssessmentProvider()

    def assess(self, candidate: CandidateEvent) -> AssessmentOutput:
        try:
            output = self._assess_http(candidate)
            validate_assessment_output(output)
            return output
        except Exception:  # noqa: BLE001 - AI failures must not break the pipeline.
            return self.fallback.assess(candidate)

    def _assess_http(self, candidate: CandidateEvent) -> AssessmentOutput:
        payload = _candidate_payload(candidate)
        response = httpx.post(
            urljoin(self.base_url, "v1/chat/completions"),
            headers=self._headers(),
            json={
                "model": self.model,
                "messages": [
                    {
                        "role": "system",
                        "content": _system_prompt(),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            timeout=45,
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return AssessmentOutput(
            bullish_score=int(parsed["bullish_score"]),
            confidence_score=int(parsed["confidence_score"]),
            event_type=str(parsed["event_type"]),
            impact_horizon=str(parsed["impact_horizon"]),
            risk_flags=[str(flag) for flag in parsed.get("risk_flags", [])],
            cn_title=str(parsed["cn_title"]),
            cn_summary=str(parsed["cn_summary"]),
            cn_bullish_reason=str(parsed["cn_bullish_reason"]),
            cn_risk_note=str(parsed["cn_risk_note"]),
            evidence_summary=str(parsed["evidence_summary"]),
            model_version=f"http-{self.model}",
            prompt_version=HTTP_PROMPT_VERSION,
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers


def validate_assessment_output(output: AssessmentOutput) -> None:
    if not 0 <= output.bullish_score <= 100:
        raise ValueError("bullish_score must be between 0 and 100")
    if not 0 <= output.confidence_score <= 100:
        raise ValueError("confidence_score must be between 0 and 100")

    required_text_fields = {
        "event_type": output.event_type,
        "impact_horizon": output.impact_horizon,
        "cn_title": output.cn_title,
        "cn_summary": output.cn_summary,
        "cn_bullish_reason": output.cn_bullish_reason,
        "cn_risk_note": output.cn_risk_note,
        "evidence_summary": output.evidence_summary,
        "model_version": output.model_version,
        "prompt_version": output.prompt_version,
    }
    for field_name, value in required_text_fields.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field_name} must be a non-empty string")

    if not isinstance(output.risk_flags, list) or not all(
        isinstance(flag, str) and flag.strip() for flag in output.risk_flags
    ):
        raise ValueError("risk_flags must be a list of non-empty strings")


def get_assessment_provider(provider_name: str | None = None) -> AssessmentProvider:
    normalized = (provider_name or "heuristic").strip().lower()
    if normalized.startswith(("http://", "https://")):
        settings = get_settings()
        return HttpAssessmentProvider(
            base_url=provider_name or settings.ai_provider,
            model=settings.ai_model,
            api_key=settings.ai_api_key,
        )
    if normalized in {"", "heuristic", "local", "heuristic-local"}:
        return HeuristicAssessmentProvider()
    raise ValueError(f"unsupported AI provider: {provider_name}")


def assessment_result_to_dict(result: AssessmentResult) -> dict[str, object]:
    return {
        "candidate_event_id": result.candidate_event_id,
        "ai_assessment_id": result.ai_assessment_id,
        "status": result.status,
        "reason": result.reason,
    }


def ai_assessment_to_dict(assessment: AIAssessment) -> dict[str, object]:
    return {
        "id": assessment.id,
        "candidate_event_id": assessment.candidate_event_id,
        "bullish_score": assessment.bullish_score,
        "confidence_score": assessment.confidence_score,
        "event_type": assessment.event_type,
        "impact_horizon": assessment.impact_horizon,
        "risk_flags_json": assessment.risk_flags_json,
        "cn_title": assessment.cn_title,
        "cn_summary": assessment.cn_summary,
        "cn_bullish_reason": assessment.cn_bullish_reason,
        "cn_risk_note": assessment.cn_risk_note,
        "evidence_summary": assessment.evidence_summary,
        "model_version": assessment.model_version,
        "prompt_version": assessment.prompt_version,
        "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
    }


def _raw_item(candidate: CandidateEvent) -> RawItem:
    return candidate.normalized_event.raw_item


def _candidate_payload(candidate: CandidateEvent) -> dict[str, object]:
    event = candidate.normalized_event
    raw_item = event.raw_item
    source = raw_item.source
    return {
        "ticker": event.ticker,
        "company_name": event.company_name,
        "event_type": candidate.event_type,
        "rule_id": candidate.rule_id,
        "rule_score": candidate.rule_score,
        "evidence": candidate.evidence_json or {},
        "source": {
            "name": source.name,
            "type": source.source_type,
            "trust_level": source.trust_level,
        },
        "content": {
            "title": raw_item.raw_title,
            "summary": raw_item.raw_summary,
            "body_excerpt": (raw_item.raw_body or "")[:6000],
            "url": raw_item.canonical_url or raw_item.url,
            "published_at": raw_item.published_at.isoformat()
            if raw_item.published_at
            else None,
            "content_quality_score": raw_item.content_quality_score or 0,
        },
    }


def _system_prompt() -> str:
    return (
        "你是美股新闻风控型评分器。只输出 JSON，不要输出 markdown。"
        "请基于英文原文判断是否属于超级利好，邮件素材必须为中文。"
        "普通利好、营销软文、传闻、没有财务影响的产品新闻不能给高分。"
        "JSON 字段必须包含 bullish_score, confidence_score, event_type, "
        "impact_horizon, risk_flags, cn_title, cn_summary, cn_bullish_reason, "
        "cn_risk_note, evidence_summary。分数范围为 0 到 100。"
    )


def _source_trust(candidate: CandidateEvent) -> int:
    return _raw_item(candidate).source.trust_level


def _confidence_score(candidate: CandidateEvent) -> int:
    raw_item = _raw_item(candidate)
    score = min(100, max(0, _source_trust(candidate)))
    if raw_item.content_quality_score:
        score = int((score * 0.7) + (raw_item.content_quality_score * 0.3))
    if raw_item.canonical_url:
        score += 3
    if candidate.evidence_json and candidate.evidence_json.get("matches"):
        score += min(5, len(candidate.evidence_json["matches"]))
    return min(100, score)


def _bullish_score(candidate: CandidateEvent) -> int:
    score = candidate.rule_score
    evidence_count = len((candidate.evidence_json or {}).get("matches", []))
    score += min(5, evidence_count)
    if _source_trust(candidate) >= 90:
        score += 5
    return min(100, score)


def _risk_flags(candidate: CandidateEvent) -> list[str]:
    flags: list[str] = []
    raw_item = _raw_item(candidate)
    if _source_trust(candidate) < 70:
        flags.append("source_trust_medium_or_low")
    if (raw_item.content_quality_score or 0) < 70:
        flags.append("content_quality_moderate")
    return flags


def _cn_summary(candidate: CandidateEvent) -> str:
    event = candidate.normalized_event
    event_type = EVENT_TYPE_CN.get(candidate.event_type, candidate.event_type)
    return (
        f"{event.ticker}（{event.company_name}）出现{event_type}候选事件："
        f"{event.normalized_title}。"
    )


def _cn_bullish_reason(candidate: CandidateEvent) -> str:
    event_type = EVENT_TYPE_CN.get(candidate.event_type, candidate.event_type)
    matches = (candidate.evidence_json or {}).get("matches", [])
    evidence = "、".join(matches[:5]) if matches else "规则命中证据"
    return (
        f"该消息命中“{event_type}”规则，规则分为 {candidate.rule_score}/100。"
        f"关键证据包括：{evidence}。"
    )


def _cn_risk_note(candidate: CandidateEvent, risk_flags: list[str]) -> str:
    if not risk_flags:
        return "当前候选事件未发现明显传闻、付费推广或非约束性协议等阻断信号。"
    flag_text = "、".join(risk_flags)
    return f"仍需注意以下风险标记：{flag_text}。后续决策阶段会继续用高阈值过滤。"


def _evidence_summary(candidate: CandidateEvent) -> str:
    raw_item = _raw_item(candidate)
    source = raw_item.source
    matches = (candidate.evidence_json or {}).get("matches", [])
    evidence = "；".join(matches[:5]) if matches else "无规则证据片段"
    return (
        f"来源：{source.name}，可信等级 {source.trust_level}/100；"
        f"正文质量 {raw_item.content_quality_score or 0}/100；"
        f"规则证据：{evidence}。"
    )


def build_heuristic_assessment(candidate: CandidateEvent) -> AssessmentOutput:
    risk_flags = _risk_flags(candidate)
    event = candidate.normalized_event
    cn_event_type = EVENT_TYPE_CN.get(candidate.event_type, candidate.event_type)
    return AssessmentOutput(
        bullish_score=_bullish_score(candidate),
        confidence_score=_confidence_score(candidate),
        event_type=candidate.event_type,
        impact_horizon="short_term",
        risk_flags=risk_flags,
        cn_title=f"{event.ticker} {cn_event_type}",
        cn_summary=_cn_summary(candidate),
        cn_bullish_reason=_cn_bullish_reason(candidate),
        cn_risk_note=_cn_risk_note(candidate, risk_flags),
        evidence_summary=_evidence_summary(candidate),
    )


def assess_candidate_event(
    session: Session, *, candidate_event_id: int, provider_name: str | None = None
) -> AssessmentResult:
    candidate = session.get(CandidateEvent, candidate_event_id)
    if candidate is None:
        raise ValueError(f"candidate event not found: {candidate_event_id}")

    provider = get_assessment_provider(provider_name)
    output = provider.assess(candidate)
    validate_assessment_output(output)
    existing = session.scalar(
        select(AIAssessment).where(
            AIAssessment.candidate_event_id == candidate.id,
            AIAssessment.model_version == output.model_version,
            AIAssessment.prompt_version == output.prompt_version,
        )
    )
    if existing is not None:
        return AssessmentResult(candidate.id, existing.id, "skipped", "assessment already exists")

    assessment = AIAssessment(
        candidate_event_id=candidate.id,
        bullish_score=output.bullish_score,
        confidence_score=output.confidence_score,
        event_type=output.event_type,
        impact_horizon=output.impact_horizon,
        risk_flags_json=output.risk_flags,
        cn_title=output.cn_title,
        cn_summary=output.cn_summary,
        cn_bullish_reason=output.cn_bullish_reason,
        cn_risk_note=output.cn_risk_note,
        evidence_summary=output.evidence_summary,
        model_version=output.model_version,
        prompt_version=output.prompt_version,
    )
    session.add(assessment)
    session.commit()
    session.refresh(assessment)
    return AssessmentResult(candidate.id, assessment.id, "created", "assessment created")


def assess_pending_candidate_events(
    session: Session, *, limit: int = 20, provider_name: str | None = None
) -> list[AssessmentResult]:
    assessed_subquery = select(AIAssessment.candidate_event_id)
    candidates = list(
        session.scalars(
            select(CandidateEvent)
            .where(CandidateEvent.id.not_in(assessed_subquery))
            .order_by(CandidateEvent.created_at)
            .limit(limit)
        )
    )
    return [
        assess_candidate_event(
            session, candidate_event_id=candidate.id, provider_name=provider_name
        )
        for candidate in candidates
    ]


def list_ai_assessments(
    session: Session, *, event_type: str | None = None, limit: int = 20
) -> list[AIAssessment]:
    stmt = select(AIAssessment).order_by(AIAssessment.created_at.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(AIAssessment.event_type == event_type)
    return list(session.scalars(stmt))
