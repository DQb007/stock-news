from __future__ import annotations

from stock_news.sec_edgar import _company_ciks, parse_recent_8k_filings


def test_company_ciks_normalizes_zero_padding() -> None:
    companies = _company_ciks(
        {"company_ciks": [{"ticker": "aapl", "cik": "320193"}, {"ticker": "", "cik": "1"}]}
    )

    assert len(companies) == 1
    assert companies[0].ticker == "AAPL"
    assert companies[0].cik == "0000320193"


def test_parse_recent_8k_filings_filters_supported_forms() -> None:
    payload = {
        "filings": {
            "recent": {
                "form": ["10-Q", "8-K", "8-K/A"],
                "accessionNumber": ["skip", "0000320193-26-000001", "0000320193-26-000002"],
                "filingDate": ["2026-01-01", "2026-05-01", "2026-05-02"],
                "reportDate": ["2026-01-01", "2026-04-30", ""],
                "primaryDocument": ["skip.htm", "aapl-8k.htm", "aapl-8ka.htm"],
            }
        }
    }

    filings = parse_recent_8k_filings(payload, ticker="AAPL", cik="0000320193", limit=10)

    assert [filing.form for filing in filings] == ["8-K", "8-K/A"]
    assert filings[0].accession_number == "0000320193-26-000001"
    assert filings[1].report_date is None
