from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from stock_news.models import EmailRecipient, NewsSource, WatchlistSymbol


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


def recipient_to_dict(recipient: EmailRecipient) -> dict[str, object]:
    return {
        "id": recipient.id,
        "email": recipient.email,
        "name": recipient.name,
        "recipient_group": recipient.recipient_group,
        "enabled": recipient.enabled,
        "notes": recipient.notes,
        "created_at": recipient.created_at.isoformat() if recipient.created_at else None,
        "updated_at": recipient.updated_at.isoformat() if recipient.updated_at else None,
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


def upsert_source(
    session: Session,
    *,
    name: str,
    source_type: str,
    trust_level: int,
    fetch_interval_seconds: int,
    enabled: bool,
    config_json: dict | None,
) -> NewsSource:
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("news source name is required")
    if not source_type.strip():
        raise ValueError("news source type is required")
    if not 0 <= trust_level <= 100:
        raise ValueError("trust_level must be between 0 and 100")
    if fetch_interval_seconds <= 0:
        raise ValueError("fetch_interval_seconds must be positive")

    source = session.scalar(select(NewsSource).where(NewsSource.name == normalized_name))
    if source is None:
        source = NewsSource(name=normalized_name)
        session.add(source)

    source.source_type = source_type.strip()
    source.trust_level = trust_level
    source.fetch_interval_seconds = fetch_interval_seconds
    source.enabled = enabled
    source.config_json = config_json or {}
    session.commit()
    session.refresh(source)
    return source


def delete_source(session: Session, *, name: str) -> bool:
    source = session.scalar(select(NewsSource).where(NewsSource.name == name.strip()))
    if source is None:
        return False
    session.delete(source)
    session.commit()
    return True


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise ValueError(f"invalid email recipient: {email}")
    return normalized


def upsert_recipient(
    session: Session,
    *,
    email: str,
    name: str | None,
    recipient_group: str,
    enabled: bool,
    notes: str | None,
) -> EmailRecipient:
    normalized_email = _normalize_email(email)
    recipient = session.scalar(
        select(EmailRecipient).where(EmailRecipient.email == normalized_email)
    )
    if recipient is None:
        recipient = EmailRecipient(email=normalized_email)
        session.add(recipient)

    recipient.name = name.strip() if name else None
    recipient.recipient_group = recipient_group.strip() or "internal-team"
    recipient.enabled = enabled
    recipient.notes = notes.strip() if notes else None
    session.commit()
    session.refresh(recipient)
    return recipient


def list_recipients(
    session: Session,
    *,
    recipient_group: str | None = None,
    enabled: bool | None = None,
) -> list[EmailRecipient]:
    stmt = select(EmailRecipient).order_by(EmailRecipient.recipient_group, EmailRecipient.email)
    if recipient_group:
        stmt = stmt.where(EmailRecipient.recipient_group == recipient_group.strip())
    if enabled is not None:
        stmt = stmt.where(EmailRecipient.enabled == enabled)
    return list(session.scalars(stmt))


def set_recipient_enabled(
    session: Session, *, email: str, enabled: bool
) -> EmailRecipient:
    normalized_email = _normalize_email(email)
    recipient = session.scalar(
        select(EmailRecipient).where(EmailRecipient.email == normalized_email)
    )
    if recipient is None:
        raise ValueError(f"email recipient not found: {normalized_email}")
    recipient.enabled = enabled
    session.commit()
    session.refresh(recipient)
    return recipient


def delete_recipient(session: Session, *, email: str) -> bool:
    normalized_email = _normalize_email(email)
    recipient = session.scalar(
        select(EmailRecipient).where(EmailRecipient.email == normalized_email)
    )
    if recipient is None:
        return False
    session.delete(recipient)
    session.commit()
    return True
