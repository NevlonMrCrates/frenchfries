"""Run records, failures, and the section 9 response bodies."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.listing import Listing, require_aware_datetime
from app.models.profile import Profile, SearchMode


class StageId(str, Enum):
    profile = "profile"
    discovery = "discovery"
    extraction = "extraction"
    normalise = "normalise"
    rank = "rank"
    verify = "verify"
    present = "present"


class RunState(str, Enum):
    """States implied by starting a run, `run_completed`, and cancel."""

    running = "running"
    completed = "completed"
    cancelled = "cancelled"


class SourceFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    url: str = Field(min_length=1)
    stage: StageId
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_aware(cls, value: datetime) -> datetime:
        return require_aware_datetime(value)


class SourceCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    official: int = Field(default=0, ge=0)
    ats: int = Field(default=0, ge=0)
    platform: int = Field(default=0, ge=0)


class RunStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    searches: int = Field(default=0, ge=0)
    pages_fetched: int = Field(default=0, ge=0)
    agent_runs: int = Field(default=0, ge=0)
    grok_tokens: int = Field(default=0, ge=0)
    cache_hits: int = Field(default=0, ge=0)
    elapsed_seconds: float = Field(default=0, ge=0)
    coverage_by_source_type: SourceCoverage = Field(default_factory=SourceCoverage)


class SearchAccepted(BaseModel):
    """Body returned by POST /api/searches."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)


class SearchSnapshot(BaseModel):
    """Body returned by GET /api/searches/{id}."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    mode: SearchMode
    state: RunState
    profile: Profile | None = None
    listings: list[Listing] = Field(default_factory=list)
    failures: list[SourceFailure] = Field(default_factory=list)
    stats: RunStats = Field(default_factory=RunStats)


__all__ = [
    "Listing",
    "Profile",
    "RunState",
    "RunStats",
    "SearchAccepted",
    "SearchMode",
    "SearchSnapshot",
    "SourceCoverage",
    "SourceFailure",
    "StageId",
]
