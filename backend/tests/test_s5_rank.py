import pytest

from datetime import datetime, timezone

from app.models.listing import Listing
from app.models.profile import SearchRequest
from app.stages.s5_rank import rank_listing, rank_listings, target_boost


def _request(mode: str = "discover", **overrides: object) -> SearchRequest:
    payload: dict[str, object] = {
        "mode": mode,
        "profile_text": "Computer Science student with Python and SQL experience",
        "degree": "Computer Science",
        "grad_year": 2027,
        "skills": ["Python", "SQL"],
        "preferred_roles": ["Software Engineering Intern"],
        "target_companies": [],
        "locations": ["Bangalore"],
    }
    payload.update(overrides)
    return SearchRequest.model_validate(payload)


def _listing(**overrides: object) -> Listing:
    payload: dict[str, object] = {
        "id": "listing",
        "search_mode": "discover",
        "company": "Example Corp",
        "role_title": "Software Engineering Intern",
        "source_type": "platform",
        "source_url": "https://example.com/jobs/1",
        "location": "Bengaluru",
        "eligibility": "Open to undergraduate students",
        "skills_required": ["Python", "SQL"],
        "retrieved_at": datetime(2026, 12, 14, tzinfo=timezone.utc).isoformat(),
    }
    payload.update(overrides)
    return Listing.model_validate(payload)


@pytest.mark.asyncio
async def test_required_and_preferred_skill_scoring() -> None:
    listing = await rank_listing(_listing(skills_preferred=["Python"]), _request())
    assert listing.match_score is not None
    assert listing.score_breakdown is not None
    assert listing.match_rationale is not None
    assert listing.score_breakdown.required_skills == 40
    assert listing.score_breakdown.preferred_skills == 10


@pytest.mark.asyncio
async def test_no_required_skills_get_half_credit_and_lower_confidence() -> None:
    listing = await rank_listing(_listing(skills_required=[], confidence=0.8), _request())
    assert listing.score_breakdown is not None
    assert listing.score_breakdown.required_skills == 20
    assert listing.confidence == 0.5


@pytest.mark.asyncio
async def test_clearly_not_eligible_is_capped_at_30() -> None:
    listing = await rank_listing(
        _listing(eligibility="Full-time only; experienced professionals only"),
        _request(),
    )
    assert listing.match_score == 30
    assert listing.match_rationale is not None
    assert listing.match_rationale.eligibility_label.value == "not_eligible"


@pytest.mark.asyncio
async def test_hybrid_target_boost_is_separate_and_sorting_is_visible() -> None:
    request = _request(mode="hybrid", target_companies=["Example Corp"])
    listing = await rank_listing(_listing(), request)
    assert listing.target_boost == 5
    assert listing.match_score is not None
    assert listing.match_score <= 100


@pytest.mark.asyncio
async def test_optional_preferences_never_remove_roles() -> None:
    request = _request(locations=["Mumbai"], work_modes=["remote"])
    listings = await rank_listings([_listing()], request)
    assert len(listings) == 1
