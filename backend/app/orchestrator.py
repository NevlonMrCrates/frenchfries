"""Fixed-sequence live search orchestrator."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from app.clients.tinyfish import TinyFishClient
from app.core.evidence import NOT_STATED, normalise_whitespace, quote_is_present
from app.core.urls import canonicalise_url
from app.events import (
    ListingAddedEvent,
    RunCompletedEvent,
    StageStartedEvent,
    StatsEvent,
)
from app.models.listing import (
    Listing,
    ListingStatus,
    MatchRationale,
    ScoreBreakdown,
    SourceType,
)
from app.models.profile import Profile, SearchRequest
from app.models.run import (
    RunState,
    RunStats,
    SearchSnapshot,
    SourceFailure,
    StageId,
)


class SearchOrchestrator:
    def __init__(self, tinyfish_api_key: str, grok_api_key: str | None = None,
                 grok_model: str | None = None) -> None:
        self.tinyfish = TinyFishClient(tinyfish_api_key)
        self.grok_api_key = grok_api_key
        self.grok_model = grok_model
        self.runs: dict[str, SearchSnapshot] = {}
        self.events: dict[str, list[dict]] = {}
        self.started_at: dict[str, datetime] = {}

    def start(self, request: SearchRequest) -> str:
        run_id = str(uuid4())
        profile = self._fallback_profile(request)
        self.runs[run_id] = SearchSnapshot(
            run_id=run_id,
            mode=request.mode,
            state=RunState.running,
            profile=profile,
        )
        self.events[run_id] = []
        self.started_at[run_id] = datetime.now(timezone.utc)
        return run_id

    def snapshot(self, run_id: str) -> SearchSnapshot | None:
        return self.runs.get(run_id)

    def event_values(self, run_id: str) -> list[dict]:
        return self.events.get(run_id, [])

    def cancel(self, run_id: str) -> None:
        snapshot = self.runs.get(run_id)
        if snapshot is not None:
            snapshot.state = RunState.cancelled

    def _fallback_profile(self, request: SearchRequest) -> Profile:
        roles = request.preferred_roles or ["intern", "trainee"]
        skills = request.skills or []
        location = request.locations[0] if request.locations else "India"
        role_query = " ".join(roles)
        skill_query = " ".join(skills)
        query = f"{role_query} {skill_query} internship {location}".strip()
        from app.models.profile import PlannedQuery
        return Profile(
            normalised_skills=skills,
            role_synonyms=roles,
            queries=[PlannedQuery(query=query, purpose="find internships", location="IN")],
        )

    def _emit(self, run_id: str, event: dict) -> None:
        self.events.setdefault(run_id, []).append(event)

    async def run(self, run_id: str, request: SearchRequest) -> None:
        snapshot = self.runs[run_id]
        now = datetime.now(timezone.utc)
        self._emit(run_id, StageStartedEvent(
            event="stage_started", run_id=run_id, sequence=1, timestamp=now, stage=StageId.profile,
        ).model_dump(mode="json"))
        snapshot.profile = self._fallback_profile(request)

        now = datetime.now(timezone.utc)
        self._emit(run_id, StageStartedEvent(
            event="stage_started", run_id=run_id, sequence=2, timestamp=now, stage=StageId.discovery,
        ).model_dump(mode="json"))
        planned = snapshot.profile.queries[0]
        try:
            search_data = await self.tinyfish.search(
                planned.query,
                purpose=planned.purpose,
                location="IN",
                include_domains=planned.include_domains,
                exclude_domains=planned.exclude_domains,
            )
            snapshot.stats.searches = 1
        except Exception as exc:
            error_message = str(exc).strip() or exc.__class__.__name__
            failure = SourceFailure(
                url=TinyFishSearchURL(),
                stage=StageId.discovery,
                code="SEARCH_FAILED",
                message=error_message,
                timestamp=datetime.now(timezone.utc),
            )
            snapshot.failures.append(failure)
            snapshot.state = RunState.completed
            self._emit(run_id, StatsEvent(
                event="stats", run_id=run_id,
                sequence=3,
                timestamp=datetime.now(timezone.utc),
                stats=snapshot.stats,
            ).model_dump(mode="json"))
            self._emit(run_id, RunCompletedEvent(
                event="run_completed", run_id=run_id,
                sequence=4,
                timestamp=datetime.now(timezone.utc),
            ).model_dump(mode="json"))
            return

        candidates = self._parse_search(search_data)
        for candidate in candidates[:10]:
            url = candidate["url"]
            now = datetime.now(timezone.utc)
            self._emit(run_id, {
                "event": "source_found",
                "run_id": run_id,
                "sequence": len(self.events[run_id]) + 1,
                "timestamp": now.isoformat(),
                "url": url,
                "domain": candidate["domain"],
                "source_type": candidate["source_type"].value,
                "query": planned.query,
            })

        now = datetime.now(timezone.utc)
        self._emit(run_id, StageStartedEvent(
            event="stage_started", run_id=run_id, sequence=len(self.events[run_id]) + 1,
            timestamp=now, stage=StageId.extraction,
        ).model_dump(mode="json"))
        urls = [candidate["url"] for candidate in candidates[:10]]
        if not urls:
            snapshot.state = RunState.completed
            self._finish(run_id, snapshot)
            return

        try:
            for start in range(0, len(urls), 10):
                batch = urls[start:start + 10]
                fetch_data = await self.tinyfish.fetch(batch, ttl=0)
                snapshot.stats.pages_fetched += len(batch)
                await self._extract_fetch_result(
                    run_id, snapshot, request, batch, fetch_data,
                    {candidate["url"]: candidate for candidate in candidates},
                )
        except Exception as exc:
            error_message = str(exc).strip() or exc.__class__.__name__
            snapshot.failures.append(SourceFailure(
                url=FETCH_FALLBACK_URL(),
                stage=StageId.extraction,
                code="FETCH_FAILED",
                message=error_message,
                timestamp=datetime.now(timezone.utc),
            ))

        snapshot.state = RunState.completed
        self._finish(run_id, snapshot)

    def _parse_search(self, data: dict) -> list[dict]:
        rows = data.get("results") or data.get("items") or data.get("data") or []
        if not isinstance(rows, list):
            return []
        candidates = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            url = row.get("url") or row.get("link")
            title = row.get("title") or row.get("name")
            snippet = row.get("snippet") or row.get("description") or ""
            if not isinstance(url, str) or not isinstance(title, str):
                continue
            try:
                url = canonicalise_url(url)
            except Exception:
                continue
            if url in seen:
                continue
            seen.add(url)
            domain = urlparse(url).hostname or ""
            source_type = SourceType.platform
            candidates.append({
                "url": url,
                "title": title,
                "snippet": snippet if isinstance(snippet, str) else "",
                "domain": domain,
                "source_type": source_type,
            })
        return candidates

    async def _extract_fetch_result(
        self,
        run_id: str,
        snapshot: SearchSnapshot,
        request: SearchRequest,
        batch: list[str],
        data: dict,
        candidates_by_url: dict[str, dict],
    ) -> None:
        pages = data.get("results") or data.get("pages") or data.get("data") or []
        if not isinstance(pages, list):
            pages = [{"url": url, "text": "", "links": []} for url in batch]
        for index, page in enumerate(pages):
            if not isinstance(page, dict):
                continue
            url = page.get("url") or (batch[index] if index < len(batch) else "")
            text = page.get("text") or page.get("content") or page.get("markdown") or ""
            links = page.get("links") or []
            if not isinstance(url, str) or not isinstance(text, str):
                continue
            candidate = candidates_by_url.get(canonicalise_url(url), {})
            candidate_title = candidate.get("title")
            title = (
                candidate_title
                if isinstance(candidate_title, str)
                and 8 <= len(candidate_title) <= 180
                and quote_is_present(candidate_title, text)
                else self._title_from_page(text, url)
            )
            if title == NOT_STATED:
                continue
            evidence_quote = normalise_whitespace(title)
            if not quote_is_present(evidence_quote, text):
                continue
            canonical = canonicalise_url(url)
            listing_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
            listing = Listing(
                id=listing_id,
                search_mode=request.mode,
                company=NOT_STATED,
                role_title=title,
                source_type=candidate.get("source_type", SourceType.platform),
                source_url=canonical,
                location=request.locations[0] if request.locations else NOT_STATED,
                work_mode="not_stated",
                retrieved_at=datetime.now(timezone.utc),
                status=ListingStatus.unverified,
                confidence=0.5,
                evidence={
                    "role_title": {
                        "quote": evidence_quote,
                        "url": canonical,
                    }
                },
            )
            snapshot.listings.append(listing)
            self._emit(run_id, ListingAddedEvent(
                event="listing_added", run_id=run_id,
                sequence=len(self.events[run_id]) + 1,
                timestamp=datetime.now(timezone.utc),
                listing=listing,
            ).model_dump(mode="json"))

    def _title_from_page(self, text: str, url: str) -> str:
        lines = [normalise_whitespace(line) for line in text.splitlines()]
        candidates = [line for line in lines if 8 <= len(line) <= 180]
        keywords = ("intern", "trainee", "apprentice", "graduate", "summer")
        for line in candidates:
            lowered = line.lower()
            if any(word in lowered for word in keywords):
                return line
        return NOT_STATED

    def _finish(self, run_id: str, snapshot: SearchSnapshot) -> None:
        started_at = self.started_at.get(run_id)
        snapshot.stats.elapsed_seconds = (
            (datetime.now(timezone.utc) - started_at).total_seconds()
            if started_at is not None else 0.0
        )
        snapshot.stats.coverage_by_source_type.official = len([
            listing for listing in snapshot.listings if listing.source_type == SourceType.official
        ])
        snapshot.stats.coverage_by_source_type.platform = len([
            listing for listing in snapshot.listings if listing.source_type == SourceType.platform
        ])
        snapshot.stats.coverage_by_source_type.ats = len([
            listing for listing in snapshot.listings if listing.source_type == SourceType.ats
        ])
        self._emit(run_id, StatsEvent(
            event="stats", run_id=run_id,
            sequence=len(self.events[run_id]) + 1,
            timestamp=datetime.now(timezone.utc),
            stats=snapshot.stats,
        ).model_dump(mode="json"))
        self._emit(run_id, RunCompletedEvent(
            event="run_completed", run_id=run_id,
            sequence=len(self.events[run_id]) + 1,
            timestamp=datetime.now(timezone.utc),
        ).model_dump(mode="json"))


def TinyFishSearchURL() -> str:
    return "https://api.search.tinyfish.ai"


def FETCH_FALLBACK_URL() -> str:
    return "https://api.fetch.tinyfish.ai"
