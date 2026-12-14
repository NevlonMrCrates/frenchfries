"""Listing, the bounty output schema. See SPECS.md section 5."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.urls import UrlRejected, assert_public_http_url
from app.models.profile import SearchMode

NOT_STATED = "not stated"


def require_aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError("timestamp must include a timezone")
    return value


class SourceType(str, Enum):
    official = "official"
    ats = "ats"
    platform = "platform"


class WorkMode(str, Enum):
    onsite = "onsite"
    hybrid = "hybrid"
    remote = "remote"
    not_stated = "not_stated"


class ListingStatus(str, Enum):
    open = "open"
    closed = "closed"
    unverified = "unverified"


class SkillTag(str, Enum):
    matched = "matched"
    related = "related"
    missing = "missing"


class RoleFit(str, Enum):
    exact = "exact"
    related = "related"
    weak = "weak"


class EligibilityLabel(str, Enum):
    eligible = "eligible"
    unclear = "unclear"
    not_eligible = "not_eligible"


class EvidenceItem(BaseModel):
    """Exact quote and the page it was taken from."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    quote: str = Field(min_length=1)
    url: str = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def public_http_url(cls, value: str) -> str:
        try:
            return assert_public_http_url(value)
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None


class SkillAssessment(BaseModel):
    """One required skill tagged against the profile."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    skill: str = Field(min_length=1)
    tag: SkillTag
    profile_quote: str | None = None

    @model_validator(mode="after")
    def quote_supports_a_match(self) -> SkillAssessment:
        quote = (self.profile_quote or "").strip()
        if self.tag in {SkillTag.matched, SkillTag.related}:
            if quote == "":
                raise ValueError("a matched or related skill quotes the profile item")
            self.profile_quote = quote
            return self
        if quote != "":
            raise ValueError("a missing skill has no profile quote")
        self.profile_quote = None
        return self


class ScoreBreakdown(BaseModel):
    """Points per scoring component. The hybrid target boost is not included."""

    model_config = ConfigDict(extra="forbid")

    required_skills: float = Field(ge=0, le=40)
    preferred_skills: float = Field(ge=0, le=10)
    role_fit: float = Field(ge=0, le=20)
    eligibility: float = Field(ge=0, le=15)
    preferences: float = Field(ge=0, le=15)


class MatchRationale(BaseModel):
    """Matched, missing, and a short reason. Related tags stay on each skill."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    skills: list[SkillAssessment] = Field(default_factory=list)
    role_fit: RoleFit
    eligibility_label: EligibilityLabel
    reason: str = Field(min_length=1)
    matched: list[str] = Field(default_factory=list)
    related: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def group_from_skills(self) -> MatchRationale:
        self.matched = [item.skill for item in self.skills if item.tag is SkillTag.matched]
        self.related = [item.skill for item in self.skills if item.tag is SkillTag.related]
        self.missing = [item.skill for item in self.skills if item.tag is SkillTag.missing]
        return self


class Listing(BaseModel):
    """One internship. Scores stay null until ranking. Status starts unverified."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1)
    search_mode: SearchMode
    company: str = Field(min_length=1)
    role_title: str = Field(min_length=1)
    source_type: SourceType
    source_url: str
    location: str = NOT_STATED
    work_mode: WorkMode = WorkMode.not_stated
    duration: str = NOT_STATED
    stipend: str = NOT_STATED
    eligibility: str = NOT_STATED
    skills_required: list[str] = Field(default_factory=list)
    skills_preferred: list[str] = Field(default_factory=list)
    deadline: str = NOT_STATED
    deadline_ambiguous: bool = False
    apply_url: str = NOT_STATED
    preferred_source: str = NOT_STATED
    all_source_urls: list[str] = Field(default_factory=list)
    retrieved_at: datetime
    match_score: float | None = Field(default=None, ge=0, le=100)
    match_rationale: MatchRationale | None = None
    score_breakdown: ScoreBreakdown | None = None
    target_boost: Literal[0, 5] | None = None
    status: ListingStatus = ListingStatus.unverified
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence: dict[str, EvidenceItem] = Field(default_factory=dict)

    @field_validator("retrieved_at")
    @classmethod
    def retrieved_at_is_aware(cls, value: datetime) -> datetime:
        return require_aware_datetime(value)

    @field_validator("location", "duration", "stipend", "eligibility", "deadline", "apply_url", "preferred_source")
    @classmethod
    def blank_becomes_not_stated(cls, value: str) -> str:
        text = value.strip()
        if text == "":
            return NOT_STATED
        return text

    @field_validator("source_url")
    @classmethod
    def source_is_public_http(cls, value: str) -> str:
        try:
            return assert_public_http_url(value)
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None

    @field_validator("apply_url", "preferred_source")
    @classmethod
    def link_or_not_stated(cls, value: str) -> str:
        if value == NOT_STATED:
            return value
        try:
            return assert_public_http_url(value)
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None

    @field_validator("all_source_urls")
    @classmethod
    def every_source_link(cls, values: list[str]) -> list[str]:
        checked: list[str] = []
        for value in values:
            try:
                checked.append(assert_public_http_url(value))
            except UrlRejected as exc:
                raise ValueError(str(exc)) from None
        return checked

    @field_validator("skills_required", "skills_preferred")
    @classmethod
    def skill_entries(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(value == "" for value in cleaned):
            raise ValueError("entries must be non-empty")
        return cleaned
