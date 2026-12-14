"""Stage 6: live verification."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.models.listing import Listing, ListingStatus


async def verify_listing(tinyfish: object, listing: Listing) -> Listing:
    urls = list(dict.fromkeys([listing.preferred_source, listing.apply_url, listing.source_url]))
    urls = [url for url in urls if url and url != "not stated"]
    if not urls:
        listing.status = ListingStatus.unverified
        return listing
    try:
        data = await tinyfish.fetch(urls[:1], ttl=0)
    except Exception:
        listing.status = ListingStatus.unverified
        return listing

    pages = data.get("results") or data.get("pages") or data.get("data") or []
    if not isinstance(pages, list) or not pages:
        listing.status = ListingStatus.unverified
        return listing
    page = pages[0]
    if not isinstance(page, dict):
        listing.status = ListingStatus.unverified
        return listing

    status_code = page.get("status_code")
    if status_code in (404, 410):
        listing.status = ListingStatus.closed
        return listing
    text = str(page.get("text") or page.get("content") or page.get("markdown") or "")
    links = page.get("links") or []
    lowered = text.lower()
    if re.search(r"\b(position|posting|role|internship)\s+(closed|expired|filled)\b", lowered):
        listing.status = ListingStatus.closed
        return listing
    if re.search(r"\b(blocked|captcha|sign in|login required|timed out)\b", lowered):
        listing.status = ListingStatus.unverified
        return listing
    title = listing.role_title.lower()
    same_role = title in lowered if title else False
    has_apply = bool(links) or re.search(r"\b(apply|application)\b", lowered)
    listing.status = ListingStatus.open if same_role and has_apply else ListingStatus.unverified
    listing.retrieved_at = datetime.now(timezone.utc)
    return listing


async def verify_shortlist(tinyfish: object, listings: list[Listing], limit: int = 20) -> list[Listing]:
    verified = []
    for listing in listings[:limit]:
        verified.append(await verify_listing(tinyfish, listing))
    return verified + listings[limit:]
