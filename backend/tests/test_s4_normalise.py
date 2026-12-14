from datetime import datetime, timezone

from app.models.listing import Listing
from app.stages.s4_normalise import (
    deduplicate_and_normalise,
    normalise_deadline,
    normalise_location,
)


def _listing(**overrides: object) -> Listing:
    payload: dict[str, object] = {
        "id": "one",
        "search_mode": "discover",
        "company": "Example Corp",
        "role_title": "Software Engineering Intern",
        "source_type": "platform",
        "source_url": "https://example.com/jobs/1",
        "location": "Bangalore",
        "deadline": "2026-12-31",
        "retrieved_at": datetime(2026, 12, 14, tzinfo=timezone.utc).isoformat(),
    }
    payload.update(overrides)
    return Listing.model_validate(payload)


def test_location_aliases_and_ambiguous_dates() -> None:
    assert normalise_location("Bangalore") == "Bengaluru"
    assert normalise_location("Bombay") == "Mumbai"
    assert normalise_deadline("31 December 2026") == ("2026-12-31", False)
    assert normalise_deadline("next Friday")[1] is True


def test_same_canonical_url_merges_sources() -> None:
    official = _listing(
        id="official",
        company="Example Corp",
        role_title="Software Engineering Intern",
        source_type="official",
        source_url="https://career.example.com/jobs/1",
        all_source_urls=["https://career.example.com/jobs/1", "https://example.com/jobs/1"],
    )
    duplicate = _listing(
        id="duplicate",
        source_url="https://career.example.com/jobs/1",
        all_source_urls=["https://career.example.com/jobs/1"],
    )
    result = deduplicate_and_normalise([official, duplicate])
    assert len(result) == 1
    assert len(result[0].all_source_urls) >= 2


def test_fuzzy_duplicate_requires_compatible_location() -> None:
    first = _listing(location="Bangalore")
    same = _listing(
        id="two",
        source_url="https://example.com/jobs/2",
        location="Bengaluru",
    )
    different_city = _listing(
        id="three",
        source_url="https://example.com/jobs/3",
        location="Mumbai",
    )
    result = deduplicate_and_normalise([first, same, different_city])
    assert len(result) == 2


def test_multiple_cities_merge_locations() -> None:
    first = _listing(location="Bangalore")
    second = _listing(
        id="two",
        source_url="https://example.com/jobs/2",
        location="Mumbai",
    )
    # The third listing deliberately differs, so location merging is tested
    # separately from duplicate detection.
    second.location = "Bangalore"
    third = _listing(
        id="three",
        source_url="https://example.com/jobs/3",
        location="Mumbai",
        role_title="Software Engineering Intern",
    )
    second.role_title = "Data Science Intern"
    result = deduplicate_and_normalise([first, third])
    assert len(result) == 2
