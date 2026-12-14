"""Stage 4: normalisation and de-duplication."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from datetime import datetime
from urllib.parse import urlparse

from app.core.urls import canonicalise_url
from app.models.listing import Listing, NOT_STATED, SourceType


LOCATION_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
}


def normalise_location(value: str) -> str:
    text = " ".join(value.strip().split())
    return LOCATION_ALIASES.get(text.lower(), text or NOT_STATED)


def normalise_deadline(value: str) -> tuple[str, bool]:
    text = " ".join(value.strip().split())
    if not text or text.lower() in {"not stated", "rolling"}:
        return text or NOT_STATED, False
    iso_match = re.fullmatch(r"\d{4}-\d{2}-\d{2}", text)
    if iso_match:
        try:
            datetime.strptime(text, "%Y-%m-%d")
            return text, False
        except ValueError:
            return text, True
    formats = ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y")
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date().isoformat(), False
        except ValueError:
            continue
    return text, True


def ats_job_id(url: str) -> str | None:
    for pattern in (
        r"/(?:jobs?|positions?|careers)/([A-Za-z0-9_-]+)",
        r"[?&](?:job[_-]?id|id)=([A-Za-z0-9_-]+)",
    ):
        match = re.search(pattern, url, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def compatible_location(left: str, right: str) -> bool:
    left = normalise_location(left).lower()
    right = normalise_location(right).lower()
    if left in {NOT_STATED, ""} or right in {NOT_STATED, ""}:
        return True
    if left == right:
        return True
    left_parts = {part.strip() for part in re.split(r"[,;/]", left) if part.strip()}
    right_parts = {part.strip() for part in re.split(r"[,;/]", right) if part.strip()}
    return bool(left_parts & right_parts)


def fuzzy_company_title(left: Listing, right: Listing) -> bool:
    company_score = SequenceMatcher(
        None,
        left.company.lower(),
        right.company.lower(),
    ).ratio()
    title_score = SequenceMatcher(
        None,
        left.role_title.lower(),
        right.role_title.lower(),
    ).ratio()
    return company_score >= 0.90 and title_score >= 0.90


def merge_locations(left: Listing, right: Listing) -> str:
    locations: list[str] = []
    for value in (left.location, right.location):
        normalised = normalise_location(value)
        if normalised != NOT_STATED:
            locations.extend(
                item.strip()
                for item in re.split(r"[,;/]", normalised)
                if item.strip()
            )
    unique = list(dict.fromkeys(locations))
    if not unique:
        return NOT_STATED
    return ", ".join(unique)


def preferred_source(listing: Listing) -> str:
    urls = [listing.source_url, listing.apply_url, *listing.all_source_urls]
    for source_type in (SourceType.official, SourceType.ats, SourceType.platform):
        for url in urls:
            if url == NOT_STATED:
                continue
            try:
                canonical = canonicalise_url(url)
                host = urlparse(canonical).hostname or ""
            except Exception:
                continue
            if source_type is SourceType.official and any(
                marker in host for marker in ("career", "jobs", "work", "join")
            ):
                return canonical
            if source_type is listing.source_type:
                return canonical
    return canonicalise_url(listing.source_url)


def merge_two(left: Listing, right: Listing) -> Listing:
    merged = left.model_copy(deep=True)
    merged.location = merge_locations(left, right)
    merged.all_source_urls = list(
        dict.fromkeys(
            [left.source_url, left.apply_url, *left.all_source_urls,
             right.source_url, right.apply_url, *right.all_source_urls]
        )
    )
    merged.all_source_urls = [url for url in merged.all_source_urls if url != NOT_STATED]
    merged.preferred_source = preferred_source(
        merged.model_copy(update={"source_type": left.source_type})
    )

    if right.retrieved_at > merged.retrieved_at:
        merged.retrieved_at = right.retrieved_at
    merged.deadline, merged.deadline_ambiguous = normalise_deadline(merged.deadline)
    return merged


def deduplicate_and_normalise(listings: list[Listing]) -> list[Listing]:
    normalised: list[Listing] = []
    for listing in listings:
        copy = listing.model_copy(deep=True)
        copy.location = normalise_location(copy.location)
        copy.deadline, copy.deadline_ambiguous = normalise_deadline(copy.deadline)
        copy.source_url = canonicalise_url(copy.source_url)
        copy.all_source_urls = list(dict.fromkeys([
            canonicalise_url(url)
            for url in copy.all_source_urls
            if url != NOT_STATED
        ]))
        normalised.append(copy)

    merged: list[Listing] = []
    for listing in normalised:
        match_index: int | None = None
        listing_job_id = ats_job_id(listing.source_url)
        for index, existing in enumerate(merged):
            same_url = listing.source_url in existing.all_source_urls
            existing_job_id = ats_job_id(existing.source_url)
            same_ats_role = (
                listing.source_type is SourceType.ats
                and existing.source_type is SourceType.ats
                and listing_job_id is not None
                and listing_job_id == existing_job_id
                and listing.company.lower() == existing.company.lower()
            )
            fuzzy_role = (
                compatible_location(listing.location, existing.location)
                and fuzzy_company_title(listing, existing)
            )
            if same_url or same_ats_role or fuzzy_role:
                match_index = index
                break
        if match_index is None:
            merged.append(listing)
        else:
            merged[match_index] = merge_two(merged[match_index], listing)

    priority = {
        SourceType.official: 0,
        SourceType.ats: 1,
        SourceType.platform: 2,
    }
    return sorted(
        merged,
        key=lambda listing: (
            priority.get(listing.source_type, 3),
            listing.role_title.lower(),
        ),
    )
