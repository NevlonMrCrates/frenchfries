import pytest

from app.core.redact import redact_resume
from app.models.profile import Profile, SearchRequest
from app.stages.s1_profile import fallback_profile, plan_profile


def _request(mode: str = "discover", **overrides: object) -> SearchRequest:
    payload: dict[str, object] = {
        "mode": mode,
        "profile_text": "Computer Science student interested in software engineering",
        "degree": "Computer Science",
        "grad_year": 2027,
        "skills": ["Python", "SQL"],
        "preferred_roles": ["Software Engineer"],
        "target_companies": [],
        "locations": ["Bangalore"],
    }
    payload.update(overrides)
    return SearchRequest.model_validate(payload)


def test_resume_redaction_covers_email_phone_and_id_numbers() -> None:
    text = "Email student@example.com Phone +91 9876543210 Aadhaar 1234-5678-9012"
    redacted = redact_resume(text)
    assert "student@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "1234-5678-9012" not in redacted
    assert redacted.count("[REDACTED]") >= 3


def test_discover_fallback_builds_profile_queries() -> None:
    profile = fallback_profile(_request())
    assert "Python" in profile.normalised_skills
    assert len(profile.queries) >= 1
    assert len(profile.queries) <= 10
    assert all(query.location == "IN" for query in profile.queries)


def test_hybrid_limits_and_keeps_target_queries() -> None:
    profile = fallback_profile(
        _request(
            mode="hybrid",
            target_companies=["https://example.com/careers", "Example Corp"],
        )
    )
    purposes = [query.purpose for query in profile.queries]
    assert "broad profile-based discovery" in purposes
    assert "hybrid target-company discovery" in purposes
    assert len(profile.queries) <= 10


def test_targets_requires_direct_company_or_url_queries() -> None:
    profile = fallback_profile(
        _request(
            mode="targets",
            target_companies=["Example Corp", "https://example.com/careers"],
        )
    )
    assert len(profile.queries) == 2
    assert all(query.location == "IN" for query in profile.queries)


@pytest.mark.asyncio
async def test_grok_failure_falls_back_to_deterministic_profile() -> None:
    class BrokenGrok:
        async def structured(self, *args: object) -> Profile:
            raise RuntimeError("grok unavailable")

    profile = await plan_profile(_request(), BrokenGrok())
    assert profile.normalised_skills == ["Python", "SQL"]
