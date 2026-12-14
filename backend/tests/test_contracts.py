"""Contract checks. URLs here are fixtures for validation, not listings."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.events import search_event_adapter
from app.main import app
from app.models import Listing, MatchRationale, SearchMode, SearchRequest


def _request(**overrides: object) -> SearchRequest:
    payload: dict[str, object] = {
        "profile_text": "student profile",
        "degree": "degree",
        "grad_year": 2027,
        "skills": [],
        "preferred_roles": [],
        "target_companies": ["only-a-name"],
    }
    payload.update(overrides)
    return SearchRequest.model_validate(payload)


def test_hybrid_requires_target_companies() -> None:
    with pytest.raises(ValidationError):
        _request(target_companies=[])


def test_discover_allows_no_targets() -> None:
    request = _request(mode="discover", target_companies=[])
    assert request.mode is SearchMode.discover
    assert request.target_companies == []


def test_private_and_non_http_targets_are_rejected() -> None:
    for company in (
        "http://127.0.0.1/jobs",
        "http://10.1.1.1/jobs",
        "http://localhost/jobs",
        "ftp://example.com/jobs",
        "www.example.com/jobs",
    ):
        with pytest.raises(ValidationError):
            _request(target_companies=[company])


def test_public_https_target_is_kept() -> None:
    request = _request(target_companies=["https://example.com/jobs"])
    assert request.target_companies == ["https://example.com/jobs"]


def test_preferred_domains_accept_subject_labels_with_spaces() -> None:
    request = _request(
        mode="discover",
        target_companies=[],
        domains=["Data Science", "Backend", "AI & Machine Learning"],
    )
    assert request.domains == ["Data Science", "Backend", "AI & Machine Learning"]


def test_listing_missing_text_is_not_stated_and_status_is_unverified() -> None:
    listing = Listing.model_validate(
        {
            "id": "hash",
            "search_mode": "hybrid",
            "company": "posted-name",
            "role_title": "posted-title",
            "source_type": "official",
            "source_url": "https://example.com/jobs/1",
            "retrieved_at": datetime(2026, 12, 14, tzinfo=timezone.utc).isoformat(),
            "location": "  ",
        }
    )
    assert listing.location == "not stated"
    assert listing.stipend == "not stated"
    assert listing.deadline == "not stated"
    assert listing.status.value == "unverified"
    assert listing.match_score is None
    assert listing.target_boost is None


def test_listing_rejects_naive_timestamp_and_score_out_of_range() -> None:
    base = {
        "id": "hash",
        "search_mode": "hybrid",
        "company": "posted-name",
        "role_title": "posted-title",
        "source_type": "ats",
        "source_url": "https://example.com/jobs/1",
    }
    with pytest.raises(ValidationError):
        Listing.model_validate({**base, "retrieved_at": "2026-12-14T00:00:00"})
    with pytest.raises(ValidationError):
        Listing.model_validate(
            {
                **base,
                "retrieved_at": "2026-12-14T00:00:00Z",
                "match_score": 101,
            }
        )


def test_related_skill_requires_a_profile_quote() -> None:
    with pytest.raises(ValidationError):
        MatchRationale.model_validate(
            {
                "skills": [{"skill": "skill", "tag": "related", "profile_quote": None}],
                "role_fit": "related",
                "eligibility_label": "unclear",
                "reason": "short reason",
            }
        )
    rationale = MatchRationale.model_validate(
        {
            "skills": [
                {"skill": "skill", "tag": "matched", "profile_quote": "profile item"},
                {"skill": "other", "tag": "missing"},
            ],
            "role_fit": "exact",
            "eligibility_label": "eligible",
            "reason": "short reason",
            "matched": ["will-be-replaced"],
        }
    )
    assert rationale.matched == ["skill"]
    assert rationale.missing == ["other"]
    assert rationale.related == []


def test_routes_validate_and_dispatch_runs() -> None:
    client = TestClient(app)
    rejected = client.post("/api/searches", json={"mode": "hybrid"})
    assert rejected.status_code == 422
    accepted_shape = client.post(
        "/api/searches",
        json={
            "profile_text": "student profile",
            "degree": "degree",
            "grad_year": 2027,
            "skills": [],
            "preferred_roles": [],
            "target_companies": ["only-a-name"],
        },
    )
    assert accepted_shape.status_code in {202, 503}
    if accepted_shape.status_code == 202:
        run_id = accepted_shape.json()["run_id"]
        assert client.get(f"/api/searches/{run_id}").status_code == 200
        assert client.delete(f"/api/searches/{run_id}").status_code == 204
    assert client.get("/api/searches/missing/events").status_code == 404
    assert client.get("/api/searches/missing/export?format=json").status_code == 404
    missing_format = client.get("/api/searches/run/export")
    assert missing_format.status_code == 422
    assert client.get("/api/searches/run/export?format=json").status_code == 404


def test_run_completed_event_round_trip() -> None:
    event = search_event_adapter.validate_python(
        {
            "event": "run_completed",
            "run_id": "run",
            "sequence": 3,
            "timestamp": "2026-12-14T00:00:00+00:00",
        }
    )
    dumped = event.model_dump(mode="json")
    assert dumped["event"] == "run_completed"
    again = search_event_adapter.validate_python(dumped)
    assert again.sequence == 3
