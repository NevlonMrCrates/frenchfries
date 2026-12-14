from app.models.profile import SearchRequest
from app.stages.s3_extract import classify_page, evidence_gate, extract_date_code, extract_listing


def _request() -> SearchRequest:
    return SearchRequest.model_validate(
        {
            "mode": "discover",
            "profile_text": "Computer Science student",
            "degree": "Computer Science",
            "grad_year": 2027,
            "skills": ["Python"],
            "preferred_roles": ["Software Engineer"],
            "target_companies": [],
        }
    )


def test_classify_posting_index_login_and_captcha() -> None:
    assert classify_page("# Software Engineering Intern\nResponsibilities") == "posting"
    assert classify_page("open jobs", ["https://example.com/1"] * 10) == "listing_index"
    assert classify_page("Please sign in to continue") == "login_wall"
    assert classify_page("Verify you are human with CAPTCHA") == "captcha_wall"


def test_evidence_gate_removes_quotes_absent_from_page() -> None:
    assert evidence_gate("Python internship", "A Python internship is available") == "Python internship"
    assert evidence_gate("invented claim", "A Python internship is available") is None


def test_dates_are_normalised_or_left_raw() -> None:
    iso, quote = extract_date_code("Applications close 2026-12-31")
    assert iso == "2026-12-31"
    assert quote == "2026-12-31"
    ambiguous, ambiguous_quote = extract_date_code("Deadline: next Friday")
    assert ambiguous == "not stated"
    assert ambiguous_quote is None


def test_extract_listing_requires_evidence_and_public_links() -> None:
    page = """# Example Corp
# Software Engineering Intern
Location: Bangalore
Skills: Python, SQL
Deadline: 2026-12-31
Stipend: INR 25000
Duration: 6 months
Apply at https://example.com/jobs/1/apply
"""
    listing = extract_listing(
        request=_request(),
        candidate={"source_type": "platform"},
        page_url="https://example.com/jobs/1",
        page_text=page,
        links=["https://example.com/jobs/1/apply"],
    )
    assert listing is not None
    assert listing.role_title == "Software Engineering Intern"
    assert listing.location == "Bengaluru"
    assert listing.skills_required == ["Python", "SQL"]
    assert listing.deadline == "2026-12-31"
    assert listing.apply_url == "https://example.com/jobs/1/apply"
    assert listing.status.value == "unverified"
