from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
import trafilatura
from lxml import html

MIN_USABLE_CONTENT_CHARS = 500


@dataclass(frozen=True)
class ExtractedContent:
    status: str
    body: str | None
    canonical_url: str | None
    content_quality_score: int
    detail: str = ""


def hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def read_url_or_file(location: str, *, timeout_seconds: float = 15.0) -> str:
    parsed = urlparse(location)
    if parsed.scheme in {"http", "https"}:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/136.0.0.0 Safari/537.36"
            ),
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }
        response = httpx.get(
            location, headers=headers, follow_redirects=True, timeout=timeout_seconds
        )
        response.raise_for_status()
        return response.text

    if parsed.scheme == "file":
        path_text = unquote(parsed.path)
        if os.name == "nt" and len(path_text) >= 3 and path_text[0] == "/" and path_text[2] == ":":
            path_text = path_text[1:]
        path = Path(path_text)
    else:
        path = Path(location)

    return path.read_text(encoding="utf-8")


def extract_canonical_url(page_html: str) -> str | None:
    try:
        document = html.fromstring(page_html)
    except Exception:  # noqa: BLE001
        return None

    values = document.xpath(
        "//link[translate(@rel, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')="
        "'canonical']/@href"
    )
    if not values:
        return None
    canonical = str(values[0]).strip()
    return canonical or None


def score_content_quality(body: str | None) -> int:
    if not body:
        return 0
    length = len(body.strip())
    if length >= 3000:
        return 100
    if length >= 2000:
        return 90
    if length >= 1000:
        return 75
    if length >= MIN_USABLE_CONTENT_CHARS:
        return 60
    if length >= 200:
        return 30
    return 10


def extract_article_content(location: str) -> ExtractedContent:
    try:
        page_html = read_url_or_file(location)
    except Exception as exc:  # noqa: BLE001
        return ExtractedContent(
            status="article_fetch_failed",
            body=None,
            canonical_url=None,
            content_quality_score=0,
            detail=str(exc),
        )

    body = trafilatura.extract(page_html, include_comments=False, include_tables=False)
    if not body:
        body = ""

    quality = score_content_quality(body)
    canonical_url = extract_canonical_url(page_html)
    if quality < 60:
        return ExtractedContent(
            status="content_too_short",
            body=body or None,
            canonical_url=canonical_url,
            content_quality_score=quality,
        )

    return ExtractedContent(
        status="enriched",
        body=body,
        canonical_url=canonical_url,
        content_quality_score=quality,
    )
