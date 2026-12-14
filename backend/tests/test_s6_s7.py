import pytest

from datetime import datetime, timezone

from app.models.listing import Listing
from app.stages.s6_verify import verify_listing
from app.stages.s7_export import csv_safe, listings_to_csv, listings_to_json


def _listing(**overrides: object) -> Listing:
    payload: dict[str, object] = {
        "id": "listing",
        "search_mode": "discover",
        "company": "Example Corp",
        "role_title": "Software Engineering Intern",
        "source_type": "official",
        "source_url": "https://career.example.com/jobs/1",
        "apply_url": "https://career.example.com/jobs/1/apply",
        "retrieved_at": datetime(2026, 12, 14, tzinfo=timezone.utc).isoformat(),
    }
    payload.update(overrides)
    return Listing.model_validate(payload)


@pytest.mark.asyncio
async def test_closed_status_from_404() -> None:
    class FakeTinyFish:
        async def fetch(self, urls: list[str], ttl: int) -> dict:
            return {"results": [{"url": urls[0], "status_code": 404, "text": ""}]}

    listing = await verify_listing(FakeTinyFish(), _listing())
    assert listing.status.value == "closed"


@pytest.mark.asyncio
async def test_open_status_requires_role_and_apply_link() -> None:
    class FakeTinyFish:
        async def fetch(self, urls: list[str], ttl: int) -> dict:
            return {
                "results": [{
                    "url": urls[0],
                    "status_code": 200,
                    "text": "Software Engineering Intern\nApply now",
                    "links": ["https://career.example.com/jobs/1/apply"],
                }]
            }

    listing = await verify_listing(FakeTinyFish(), _listing())
    assert listing.status.value == "open"


def test_csv_formula_cells_are_escaped_and_json_is_full_schema() -> None:
    listing = _listing(company="=SUM(1)")
    csv_safe_value = csv_safe("=SUM(1)")
    assert csv_safe_value.startswith("'=")
    csv_text = listings_to_csv([listing])
    assert "role_title" in csv_text
    assert "match_score" in csv_text
    assert "'=SUM(1)" in csv_text
    json_rows = listings_to_json([listing])
    assert json_rows[0]["company"] == "=SUM(1)"
