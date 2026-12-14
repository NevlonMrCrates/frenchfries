"""Stage 3: extraction and the evidence gate."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urljoin

from app.core.evidence import NOT_STATED, normalise_whitespace, quote_is_present
from app.core.urls import canonicalise_url
from app.models.listing import Listing, ListingStatus, SourceType, WorkMode
from app.models.profile import SearchRequest

PageType = Literal["posting", "listing_index", "login_wall", "captcha_wall", "irrelevant"]


def classify_page(text: str, links: object = None) -> PageType:
    lowered = (text or "").lower()
    if re.search(r"\b(captcha|verify you are human|cloudflare)\b", lowered):
        return "captcha_wall"
    if re.search(r"\b(sign in|log in|login|required to access)\b", lowered) and len(lowered) < 500:
        return "login_wall"
    posting_markers = (
        "intern",
        "internship",
        "trainee",
        "apprentice",
        "job description",
        "responsibilities",
    )
    if any(marker in lowered for marker in posting_markers):
        if isinstance(links, list) and len(links) >= 10:
            return "listing_index"
        return "posting"
    if isinstance(links, list) and len(links) >= 10:
        return "listing_index"
    return "irrelevant"


def evidence_gate(field_quote: str | None, page_text: str) -> str | None:
    if not field_quote:
        return None
    quote = normalise_whitespace(field_quote)
    return quote if quote_is_present(quote, page_text) else None


def extract_date_code(text: str) -> tuple[str, str | None]:
    patterns = (
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b(?:\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?))[, ]+\d{4}\b",
        r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[ ]+\d{1,2}[, ]+\d{4}\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        raw = normalise_whitespace(match.group(0))
        try:
            for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
                try:
                    return datetime.strptime(raw, fmt).date().isoformat(), raw
                except ValueError:
                    continue
        except Exception:
            pass
        return raw, raw
    return NOT_STATED, None


def apply_url_from_page(page_url: str, text: str, links: object) -> str:
    candidates: list[str] = []
    candidates.extend(re.findall(r"https?://[^\s<>\])]+", text))
    if isinstance(links, list):
        candidates.extend(str(value) for value in links if isinstance(value, str))
    for candidate in candidates:
        candidate = candidate.rstrip("*.,")
        try:
            return canonicalise_url(urljoin(page_url, candidate))
        except Exception:
            continue
    return canonicalise_url(page_url)


def extract_listing(
    *,
    request: SearchRequest,
    candidate: dict,
    page_url: str,
    page_text: str,
    links: object = None,
) -> Listing | None:
    page_type = classify_page(page_text, links)
    if page_type != "posting":
        return None

    text = normalise_whitespace(page_text)
    title_match = re.search(
        r"(?im)^#{1,6}\s*(.{8,180}\b(?:intern|trainee|apprentice|graduate|summer)\b.{0,100})$",
        page_text,
    )
    if not title_match:
        for line in page_text.splitlines():
            line = normalise_whitespace(line)
            if 8 <= len(line) <= 180 and re.search(
                r"\b(?:intern|trainee|apprentice|graduate|summer)\b",
                line,
                re.IGNORECASE,
            ):
                title_match = re.match(r"(.+)", line)
                break
    if not title_match:
        return None
    role_title = evidence_gate(title_match.group(1).lstrip("# ").strip(), text)
    if role_title is None:
        return None

    company = NOT_STATED
    company_quote: str | None = None
    company_match = re.search(r"(?im)^#{1,2}\s+(.+)$", page_text)
    if company_match:
        candidate_company = normalise_whitespace(company_match.group(1))
        if not re.search(r"\b(?:intern|trainee|apprentice)\b", candidate_company, re.IGNORECASE):
            company_quote = evidence_gate(candidate_company, text)
            if company_quote:
                company = company_quote

    location = NOT_STATED
    location_quote: str | None = None
    location_match = re.search(
        r"(?im)^(?:location|based in)\s*[:\-]?\s*(.+)$",
        page_text,
    )
    if location_match:
        location_quote = evidence_gate(normalise_whitespace(location_match.group(1)), text)
        if location_quote:
            location = location_quote
    location_aliases = {
        "bangalore": "Bengaluru",
        "bengaluru": "Bengaluru",
        "bombay": "Mumbai",
        "new delhi": "Delhi",
    }
    alias_key = location.lower()
    if alias_key in location_aliases:
        location = location_aliases[alias_key]

    work_mode = WorkMode.not_stated
    if re.search(r"\b(?:fully|100%)\s+remote\b|\bremote\b", text, re.IGNORECASE):
        work_mode = WorkMode.remote
    elif re.search(r"\bhybrid\b", text, re.IGNORECASE):
        work_mode = WorkMode.hybrid
    elif re.search(r"\bon[- ]?site\b|\bin[- ]?office\b", text, re.IGNORECASE):
        work_mode = WorkMode.onsite

    stipend = NOT_STATED
    stipend_match = re.search(
        r"(?i)\b(?:INR|Rs\.?|USD)\s*[₹$]?\s*[\d][\d,.]*\b|₹\s*[\d][\d,.]*",
        page_text,
    )
    if stipend_match:
        stipend = evidence_gate(normalise_whitespace(stipend_match.group(0)), text) or NOT_STATED

    duration = NOT_STATED
    duration_match = re.search(
        r"(?i)\b\d+\s*(?:to\s+\d+\s*)?(?:week|month|months)\b",
        page_text,
    )
    if duration_match:
        duration = evidence_gate(normalise_whitespace(duration_match.group(0)), text) or NOT_STATED

    skills_required: list[str] = []
    skills_match = re.search(
        r"(?im)^[-*]?\s*skills\s*[:\-]\s*(.+)$",
        page_text,
    )
    if skills_match:
        skills_required = [
            item.strip()
            for item in skills_match.group(1).split(",")
            if item.strip()
        ]

    deadline, deadline_quote = extract_date_code(page_text)
    canonical = canonicalise_url(page_url)
    apply_url = apply_url_from_page(canonical, page_text, links)

    evidence = {
        "role_title": {"quote": role_title, "url": canonical},
    }
    for name, quote in (
        ("company", company_quote),
        ("location", location_quote),
        ("stipend", stipend_match.group(0) if stipend_match else None),
        ("duration", duration_match.group(0) if duration_match else None),
        ("deadline", deadline_quote),
        ("apply_url", apply_url if apply_url != canonical else None),
    ):
        gated = evidence_gate(normalise_whitespace(quote) if quote else None, text)
        if gated:
            evidence[name] = {"quote": gated, "url": canonical}

    import hashlib

    listing_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    all_sources = list(dict.fromkeys([canonical, apply_url]))
    return Listing(
        id=listing_id,
        search_mode=request.mode,
        company=company,
        role_title=role_title,
        source_type=candidate.get("source_type", SourceType.platform),
        source_url=canonical,
        location=location,
        work_mode=work_mode,
        duration=duration,
        stipend=stipend,
        eligibility=NOT_STATED,
        skills_required=skills_required,
        deadline=deadline,
        deadline_ambiguous=False,
        apply_url=apply_url,
        preferred_source=apply_url,
        all_source_urls=all_sources,
        retrieved_at=datetime.now(timezone.utc),
        status=ListingStatus.unverified,
        confidence=0.8,
        evidence=evidence,
    )
