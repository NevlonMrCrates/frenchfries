"""Stage 7: JSON and CSV export."""

from __future__ import annotations

import csv
import io
from typing import Iterable

from app.models.listing import Listing


def csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        text = "'" + text
    return text


def listings_to_json(listings: Iterable[Listing]) -> list[dict]:
    return [listing.model_dump(mode="json") for listing in listings]


def listings_to_csv(listings: Iterable[Listing]) -> str:
    listings = list(listings)
    if not listings:
        return ""
    fieldnames = list(listings[0].model_dump(mode="json").keys())
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for listing in listings:
        row = listing.model_dump(mode="json")
        writer.writerow({key: csv_safe(value) for key, value in row.items()})
    return output.getvalue()
