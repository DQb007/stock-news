from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.models import NewsSource, WatchlistSymbol


def _split_aliases(raw_aliases: str | None) -> list[str]:
    if not raw_aliases:
        return []
    return [alias.strip() for alias in raw_aliases.split(",") if alias.strip()]


def symbol_to_dict(symbol: WatchlistSymbol) -> dict[str, object]:
    return {
        "id": symbol.id,
        "ticker": symbol.ticker,
        "company_name": symbol.company_name,
        "aliases": symbol.aliases or [],
        "sector": symbol.sector,
        "enabled": symbol.enabled,
        "priority_weight": symbol.priority_weight,
        "created_at": symbol.created_at.isoformat() if symbol.created_at else None,
        "updated_at": symbol.updated_at.isoformat() if symbol.updated_at else None,
    }


def source_to_dict(source: NewsSource) -> dict[str, object]:
    return {
        "id": source.id,
        "name": source.name,
        "source_type": source.source_type,
        "trust_level": source.trust_level,
        "fetch_interval_seconds": source.fetch_interval_seconds,
        "enabled": source.enabled,
        "config_json": source.config_json or {},
        "created_at": source.created_at.isoformat() if source.created_at else None,
        "updated_at": source.updated_at.isoformat() if source.updated_at else None,
    }


def upsert_symbol(
    session: Session,
    *,
    ticker: str,
    company_name: str,
    aliases: str | None,
    sector: str | None,
    enabled: bool,
    priority_weight: int,
) -> WatchlistSymbol:
    normalized_ticker = ticker.strip().upper()
    symbol = session.scalar(
        select(WatchlistSymbol).where(WatchlistSymbol.ticker == normalized_ticker)
    )
    if symbol is None:
        symbol = WatchlistSymbol(ticker=normalized_ticker, company_name=company_name.strip())
        session.add(symbol)

    symbol.company_name = company_name.strip()
    symbol.aliases = _split_aliases(aliases)
    symbol.sector = sector.strip() if sector else None
    symbol.enabled = enabled
    symbol.priority_weight = priority_weight
    session.commit()
    session.refresh(symbol)
    return symbol


def list_symbols(session: Session, *, enabled: bool | None = None) -> list[WatchlistSymbol]:
    stmt = select(WatchlistSymbol).order_by(WatchlistSymbol.ticker)
    if enabled is not None:
        stmt = stmt.where(WatchlistSymbol.enabled == enabled)
    return list(session.scalars(stmt))


def set_symbol_enabled(session: Session, *, ticker: str, enabled: bool) -> WatchlistSymbol:
    normalized_ticker = ticker.strip().upper()
    symbol = session.scalar(
        select(WatchlistSymbol).where(WatchlistSymbol.ticker == normalized_ticker)
    )
    if symbol is None:
        raise ValueError(f"watchlist symbol not found: {normalized_ticker}")
    symbol.enabled = enabled
    session.commit()
    session.refresh(symbol)
    return symbol


def delete_symbol(session: Session, *, ticker: str) -> bool:
    normalized_ticker = ticker.strip().upper()
    symbol = session.scalar(
        select(WatchlistSymbol).where(WatchlistSymbol.ticker == normalized_ticker)
    )
    if symbol is None:
        return False
    session.delete(symbol)
    session.commit()
    return True


def list_sources(session: Session, *, enabled: bool | None = None) -> list[NewsSource]:
    stmt = select(NewsSource).order_by(NewsSource.name)
    if enabled is not None:
        stmt = stmt.where(NewsSource.enabled == enabled)
    return list(session.scalars(stmt))


def set_source_enabled(session: Session, *, name: str, enabled: bool) -> NewsSource:
    source = session.scalar(select(NewsSource).where(NewsSource.name == name.strip()))
    if source is None:
        raise ValueError(f"news source not found: {name}")
    source.enabled = enabled
    session.commit()
    session.refresh(source)
    return source
