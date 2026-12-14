"""SSE event shapes for GET /api/searches/{id}/events.

Every event carries run_id, a sequence number, and a timezone-aware timestamp.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

from app.core.urls import UrlRejected, assert_public_http_url, check_domain
from app.models.listing import Listing, SourceType, require_aware_datetime
from app.models.run import RunStats, SourceFailure, StageId


class _Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    sequence: int = Field(ge=1)
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_aware(cls, value: datetime) -> datetime:
        return require_aware_datetime(value)


class StageStartedEvent(_Envelope):
    event: Literal["stage_started"]
    stage: StageId


class SourceFoundEvent(_Envelope):
    """A discovery candidate. A snippet is a lead and is not part of this event."""

    event: Literal["source_found"]
    url: str
    domain: str
    source_type: SourceType
    query: str = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def public_http_url(cls, value: str) -> str:
        try:
            return assert_public_http_url(value)
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None

    @field_validator("domain")
    @classmethod
    def bare_domain(cls, value: str) -> str:
        try:
            return check_domain(value)
        except UrlRejected as exc:
            raise ValueError(str(exc)) from None


class ListingAddedEvent(_Envelope):
    event: Literal["listing_added"]
    listing: Listing


class ListingUpdatedEvent(_Envelope):
    event: Literal["listing_updated"]
    listing: Listing


class SourceFailedEvent(_Envelope):
    event: Literal["source_failed"]
    failure: SourceFailure


class StatsEvent(_Envelope):
    event: Literal["stats"]
    stats: RunStats


class RunCompletedEvent(_Envelope):
    event: Literal["run_completed"]


SearchEvent = Annotated[
    Union[
        StageStartedEvent,
        SourceFoundEvent,
        ListingAddedEvent,
        ListingUpdatedEvent,
        SourceFailedEvent,
        StatsEvent,
        RunCompletedEvent,
    ],
    Field(discriminator="event"),
]

search_event_adapter = TypeAdapter(SearchEvent)
