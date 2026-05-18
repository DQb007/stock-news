from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from stock_news.config import get_settings
from stock_news.content import hash_text
from stock_news.models import NewsSource, RawItem, WatchlistSymbol

SEC_SOURCE_NAME = "sec-edgar"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"
SEC_USER_AGENT = "stock-news/0.1 internal research alert system contact noreply@example.com"


@dataclass(frozen=True)
class SecEdgarResult:
    created: int
    skipped: int
    raw_item_ids: list[int]


@dataclass(frozen=True)
class SecCompanyConfig:
    ticker: str
    cik: str


@dataclass(frozen=True)
class SecFilingItem:
    ticker: str
    cik: str
    form: str
    accession_number: str
    filing_date: str
    report_date: str | None
    primary_document: str | None


def sec_edgar_result_to_dict(result: SecEdgarResult) -> dict[str, object]:
    return {
        "created": result.created,
        "skipped": result.skipped,
        "raw_item_ids": result.raw_item_ids,
    }


def _company_ciks(config_json: dict | None) -> list[SecCompanyConfig]:
    raw_companies = (config_json or {}).get("company_ciks", [])
    if not isinstance(raw_companies, list):
        return []

    companies: list[SecCompanyConfig] = []
    for raw_company in raw_companies:
        if not isinstance(raw_company, dict):
            continue
        ticker = str(raw_company.get("ticker", "")).strip().upper()
        cik = str(raw_company.get("cik", "")).strip().lstrip("0")
        if ticker and cik.isdigit():
            companies.append(SecCompanyConfig(ticker=ticker, cik=cik.zfill(10)))
    return companies


def _enabled_tickers(session: Session) -> set[str]:
    return set(
        session.scalars(
            select(WatchlistSymbol.ticker).where(WatchlistSymbol.enabled.is_(True))
        )
    )


def _fetch_submissions(cik: str) -> dict:
    response = httpx.get(
        SEC_SUBMISSIONS_URL.format(cik=cik),
        headers={"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def parse_recent_8k_filings(
    payload: dict, *, ticker: str, cik: str, limit: int
) -> list[SecFilingItem]:
    recent = (payload.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    accessions = recent.get("accessionNumber") or []
    filing_dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    primary_documents = recent.get("primaryDocument") or []

    filings: list[SecFilingItem] = []
    for index, form in enumerate(forms):
        if str(form).strip().upper() not in {"8-K", "8-K/A"}:
            continue
        accession = str(accessions[index]).strip() if index < len(accessions) else ""
        filing_date = str(filing_dates[index]).strip() if index < len(filing_dates) else ""
        report_date = str(report_dates[index]).strip() if index < len(report_dates) else ""
        primary_document = (
            str(primary_documents[index]).strip()
            if index < len(primary_documents)
            else ""
        )
        if not accession:
            continue
        filings.append(
            SecFilingItem(
                ticker=ticker,
                cik=cik,
                form=str(form).strip().upper(),
                accession_number=accession,
                filing_date=filing_date,
                report_date=report_date or None,
                primary_document=primary_document or None,
            )
        )
        if len(filings) >= limit:
            break
    return filings


def _filing_url(filing: SecFilingItem) -> str:
    cik_no_padding = str(int(filing.cik))
    accession_no_dashes = filing.accession_number.replace("-", "")
    document = filing.primary_document or f"{filing.accession_number}-index.html"
    return f"{SEC_ARCHIVES_BASE}/{cik_no_padding}/{accession_no_dashes}/{document}"


def ingest_sec_edgar_8k(session: Session, *, limit: int = 5) -> SecEdgarResult:
    source = session.scalar(select(NewsSource).where(NewsSource.name == SEC_SOURCE_NAME))
    if source is None:
        raise ValueError(f"news source not found: {SEC_SOURCE_NAME}")
    if source.source_type != "sec_edgar":
        raise ValueError(f"news source is not sec_edgar: {SEC_SOURCE_NAME}")

    enabled_tickers = _enabled_tickers(session)
    companies = [
        company
        for company in _company_ciks(source.config_json)
        if company.ticker in enabled_tickers
    ]

    created = 0
    skipped = 0
    raw_item_ids: list[int] = []
    per_company_limit = max(1, limit)
    max_age_hours = get_settings().news_max_age_hours
    for company in companies:
        try:
            payload = _fetch_submissions(company.cik)
        except Exception:  # noqa: BLE001 - one SEC company failure should not fail the batch.
            continue

        filings = parse_recent_8k_filings(
            payload, ticker=company.ticker, cik=company.cik, limit=per_company_limit
        )
        for filing in filings:
            published_at = _parse_date(filing.filing_date)
            if _is_stale(published_at, max_age_hours=max_age_hours):
                skipped += 1
                continue

            url = _filing_url(filing)
            title = f"{filing.ticker} SEC {filing.form} filing: {filing.accession_number}"
            summary = (
                f"SEC {filing.form} filing. filing_date={filing.filing_date}; "
                f"report_date={filing.report_date or 'unknown'}; "
                f"accession={filing.accession_number}."
            )
            fingerprint = hash_text(
                f"{source.name}|{filing.ticker}|{filing.accession_number}|{url}|{title}"
            )
            existing = session.scalar(
                select(RawItem).where(
                    or_(
                        RawItem.content_hash == fingerprint,
                        and_(
                            RawItem.source_id == source.id,
                            RawItem.source_item_id == filing.accession_number,
                        ),
                    )
                )
            )
            if existing is not None:
                skipped += 1
                raw_item_ids.append(existing.id)
                continue

            raw_item = RawItem(
                source_id=source.id,
                source_item_id=filing.accession_number,
                url=url,
                raw_title=title,
                raw_summary=summary,
                raw_body=None,
                published_at=published_at,
                fetched_at=datetime.now(UTC).replace(tzinfo=None),
                content_hash=fingerprint,
                content_fetch_status="discovered",
                content_quality_score=0,
                canonical_url=None,
            )
            session.add(raw_item)
            session.flush()
            created += 1
            raw_item_ids.append(raw_item.id)

    session.commit()
    return SecEdgarResult(created=created, skipped=skipped, raw_item_ids=raw_item_ids)


def _parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _is_stale(published_at: datetime | None, *, max_age_hours: int) -> bool:
    if published_at is None:
        return False
    now = datetime.now(UTC).replace(tzinfo=None)
    age = now - published_at
    return age > timedelta(hours=max_age_hours)
