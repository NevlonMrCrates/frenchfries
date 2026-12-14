"""Search input and the parsed profile from SPECS.md sections 5 and 6."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.urls import UrlRejected, check_company_or_url, check_domain


class SearchMode(str, Enum):
    discover = "discover"
    targets = "targets"
    hybrid = "hybrid"


class WorkModePreference(str, Enum):
    """Work modes a student can ask for. Listing pages use a separate value for unknown."""

    onsite = "onsite"
    hybrid = "hybrid"
    remote = "remote"


class PlannedQuery(BaseModel):
    """One discovery query. At most ten of these are returned by the planner."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(min_length=1)
    purpose: str | None = None
    location: str | None = None
    include_domains: list[str] = Field(default_factory=list)
    exclude_domains: list[str] = Field(default_factory=list)

    @field_validator("include_domains", "exclude_domains")
    @classmethod
    def domains_are_bare(cls, values: list[str]) -> list[str]:
        try:
            return [check_domain(value) for value in values]
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None


class Profile(BaseModel):
    """Planner output: normalised skills, role synonyms, and a query plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    normalised_skills: list[str] = Field(default_factory=list)
    role_synonyms: list[str] = Field(default_factory=list)
    queries: list[PlannedQuery] = Field(default_factory=list, max_length=10)

    @field_validator("normalised_skills", "role_synonyms")
    @classmethod
    def drop_blanks(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) != len(values):
            raise ValueError("entries must be non-empty")
        return cleaned


class SearchRequest(BaseModel):
    """Student profile and search mode. See SPECS.md section 5."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: SearchMode = SearchMode.hybrid
    profile_text: str = Field(min_length=1)
    degree: str = Field(min_length=1)
    grad_year: int
    skills: list[str]
    preferred_roles: list[str]
    target_companies: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    work_modes: list[WorkModePreference] = Field(default_factory=list)
    min_duration_months: int | None = Field(default=None, ge=0)
    min_stipend_inr: int | None = Field(default=None, ge=0)
    domains: list[str] = Field(default_factory=list)
    resume_text: str | None = Field(default=None, repr=False)

    @field_validator("skills", "preferred_roles", "locations", "domains")
    @classmethod
    def non_empty_entries(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(value == "" for value in cleaned):
            raise ValueError("entries must be non-empty")
        return cleaned

    @field_validator("domains")
    @classmethod
    def preference_domains(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            text = " ".join(value.strip().split())
            if text == "":
                raise ValueError("preferred domain entries must be non-empty")
            cleaned.append(text)
        return cleaned

    @field_validator("target_companies")
    @classmethod
    def companies_or_public_urls(cls, values: list[str]) -> list[str]:
        checked: list[str] = []
        for value in values:
            try:
                checked.append(check_company_or_url(value))
            except UrlRejected as exc:
                raise ValueError(str(exc)) from None
        return checked

    @field_validator("resume_text")
    @classmethod
    def blank_resume_is_absent(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        return value

    @model_validator(mode="after")
    def targets_require_companies(self) -> SearchRequest:
        if self.mode in {SearchMode.targets, SearchMode.hybrid} and not self.target_companies:
            raise ValueError("target_companies is required for targets and hybrid")
        return self
