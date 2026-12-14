"""Evidence gate."""

from __future__ import annotations

import re

NOT_STATED = "not stated"


def normalise_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def quote_is_present(quote: str | None, page_text: str) -> bool:
    if not quote or not quote.strip():
        return False
    return normalise_whitespace(quote) in normalise_whitespace(page_text)


def valid_apply_url(value: str | None, page_url: str, links: list[str]) -> str:
    if not value:
        return NOT_STATED
    if value in {page_url, *links}:
        return value
    return NOT_STATED
