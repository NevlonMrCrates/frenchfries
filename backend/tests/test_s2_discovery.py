import pytest

from app.models.profile import Profile, PlannedQuery, SearchRequest
from app.stages.s2_discovery import (
    discover,
    parse_candidates,
    plan_discovery_queries,
    source_type_for_url,
)


def _request(mode: str = "discover", **overrides: object) -> SearchRequest:
    payload: dict[str, object] = {
        "mode": mode,
        "profile_text": "Computer Science student",
        "degree": "Computer Science",
        "grad_year": 2027,
        "skills": ["Python"],
        "preferred_roles": ["Software Engineer"],
        "target_companies": [],
        "locations": ["Bangalore"],
    }
    payload.update(overrides)
    return SearchRequest.model_validate(payload)


def test_discover_budget_is_between_six_and_ten() -> None:
    profile = Profile(
        normalised_skills=["Python"],
        role_synonyms=["intern"],
        queries=[
            PlannedQuery(query=f"query {index}", location="IN")
            for index in range(8)
        ],
    )
    queries = plan_discovery_queries(
        _request(),
        profile,
        ats_domains=["greenhouse.io"],
        platform_domains=["internshala.com"],
    )
    assert 6 <= len(queries) <= 10
    assert all(query.location == "IN" for query in queries)


def test_hybrid_splits_broad_and_target_budget() -> None:
    profile = Profile(
        normalised_skills=["Python"],
        role_synonyms=["intern"],
        queries=[PlannedQuery(query="broad Python internship", location="IN")],
    )
    queries = plan_discovery_queries(
        _request(
            mode="hybrid",
            target_companies=["Example Corp", "https://example.com/careers"],
        ),
        profile,
        ats_domains=[],
        platform_domains=[],
    )
    purposes = [query.purpose for query in queries]
    assert any(purpose == "broad profile-based discovery" for purpose in purposes)
    assert any(purpose and "hybrid" in purpose for purpose in purposes)


def test_targets_searches_only_supplied_targets() -> None:
    profile = Profile(normalised_skills=["Python"], role_synonyms=["intern"], queries=[])
    queries = plan_discovery_queries(
        _request(mode="targets", target_companies=["Example Corp", "Other Corp"]),
        profile,
        ats_domains=[],
        platform_domains=[],
    )
    assert len(queries) == 2
    assert all("target" in (query.purpose or "") for query in queries)


def test_candidate_urls_are_canonical_and_deduplicated() -> None:
    query = PlannedQuery(query="python internship", location="IN")
    data = {
        "results": [
            {"url": "https://internshala.com/internships/?utm_source=test", "title": "Python Intern"},
            {"url": "https://internshala.com/internships/", "title": "Duplicate"},
            {"url": "ftp://example.com/jobs", "title": "Rejected"},
        ]
    }
    candidates = parse_candidates(data, query, [], ["internshala.com"])
    assert len(candidates) == 1
    assert candidates[0]["url"] == "https://internshala.com/internships/"
    assert candidates[0]["originating_query"] == "python internship"


def test_source_type_uses_config_not_company_names() -> None:
    assert source_type_for_url(
        "https://boards.greenhouse.io/acme/jobs/1", ["greenhouse.io"], []
    ).value == "ats"
    assert source_type_for_url(
        "https://internshala.com/internship/detail", [], ["internshala.com"]
    ).value == "platform"


@pytest.mark.asyncio
async def test_discover_continues_after_one_search_failure(tmp_path) -> None:
    class FakeTinyFish:
        def __init__(self) -> None:
            self.calls = 0

        async def search(self, *args: object, **kwargs: object) -> dict:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("search failed")
            return {"results": [{"url": "https://example.com/jobs/1", "title": "Python Intern"}]}

    config = tmp_path / "sources.yaml"
    config.write_text("ats: []\nplatform: []\n", encoding="utf-8")
    profile = Profile(
        normalised_skills=["Python"],
        role_synonyms=["intern"],
        queries=[PlannedQuery(query=f"query {index}", location="IN") for index in range(3)],
    )
    candidates, failures, searches = await discover(
        FakeTinyFish(),
        _request(),
        profile,
        config_path=config,
    )
    assert searches == 2
    assert len(failures) == 1
    assert len(candidates) == 1
