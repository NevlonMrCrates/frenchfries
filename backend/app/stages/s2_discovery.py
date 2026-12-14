"""Stage 2: discovery."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from app.core.urls import canonicalise_url
from app.models.listing import SourceType
from app.models.profile import Profile, PlannedQuery, SearchMode, SearchRequest


def load_source_domains(config_path: str | Path) -> dict[str, list[str]]:
    """Load ATS/platform domains. Keep company names out of this file."""

    path = Path(config_path)
    result = {"ats": [], "platform": []}
    if not path.exists():
        return result
    current: str | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith(":"):
            current = line[:-1].strip().lower()
            if current not in result:
                current = None
        elif line.startswith("-") and current:
            domain = line[1:].strip().lower().strip("'\"")
            if domain:
                result[current].append(domain)
    return result


def source_type_for_url(url: str, ats_domains: list[str], platform_domains: list[str]) -> SourceType:
    host = (urlparse(url).hostname or "").lower()
    if any(host == domain or host.endswith("." + domain) for domain in ats_domains):
        return SourceType.ats
    if any(host == domain or host.endswith("." + domain) for domain in platform_domains):
        return SourceType.platform
    if any(marker in host for marker in ("career", "jobs", "work", "join")):
        return SourceType.official
    return SourceType.platform


def plan_discovery_queries(
    request: SearchRequest,
    profile: Profile,
    *,
    ats_domains: list[str],
    platform_domains: list[str],
) -> list[PlannedQuery]:
    """Apply the three mode budgets and cap the run at 10 searches."""

    profile_queries = profile.queries[:10]
    if request.mode is SearchMode.targets:
        queries: list[PlannedQuery] = []
        for target in request.target_companies:
            if target.startswith(("http://", "https://")):
                host = urlparse(target).hostname or ""
                queries.append(
                    PlannedQuery(
                        query=f"{' '.join(request.preferred_roles or ['internship'])}",
                        purpose="check supplied careers URL",
                        location="IN",
                        include_domains=[host] if host else [],
                    )
                )
            else:
                queries.append(
                    PlannedQuery(
                        query=f"{target} internships careers roles",
                        purpose="target company careers search",
                        location="IN",
                    )
                )
        return queries[:10]

    if request.mode is SearchMode.hybrid:
        broad_budget = 6
        target_budget = 4
    else:
        broad_budget = 10
        target_budget = 0

    broad = [
        PlannedQuery(
            query=query.query,
            purpose="broad profile-based discovery",
            location=query.location or "IN",
            include_domains=query.include_domains,
            exclude_domains=query.exclude_domains,
        )
        for query in profile_queries[:broad_budget]
    ]
    queries = list(broad)

    if ats_domains:
        first = broad[0] if broad else PlannedQuery(query="internships India", location="IN")
        for domain in ats_domains[: min(2, len(ats_domains))]:
            if len(queries) >= broad_budget:
                break
            queries.append(
                PlannedQuery(
                    query=first.query,
                    purpose="ATS-domain discovery",
                    location="IN",
                    include_domains=[domain],
                )
            )

    for target in request.target_companies[:target_budget]:
        if target.startswith(("http://", "https://")):
            host = urlparse(target).hostname or ""
            queries.append(
                PlannedQuery(
                    query=f"{' '.join(request.preferred_roles or ['internship'])}",
                    purpose="hybrid supplied careers URL",
                    location="IN",
                    include_domains=[host] if host else [],
                )
            )
        else:
            queries.append(
                PlannedQuery(
                    query=f"{target} internship careers",
                    purpose="hybrid target company",
                    location="IN",
                )
            )

    return queries[:10]


def parse_candidates(
    data: dict,
    query: PlannedQuery,
    ats_domains: list[str],
    platform_domains: list[str],
) -> list[dict]:
    rows = data.get("results") or data.get("items") or data.get("data") or []
    if not isinstance(rows, list):
        return []

    candidates: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_url = row.get("url") or row.get("link")
        title = row.get("title") or row.get("name")
        snippet = row.get("snippet") or row.get("description") or ""
        if not isinstance(raw_url, str) or not isinstance(title, str):
            continue
        try:
            url = canonicalise_url(raw_url)
        except Exception:
            continue
        if url in seen:
            continue
        seen.add(url)
        host = urlparse(url).hostname or ""
        candidates.append(
            {
                "url": url,
                "title": title,
                "snippet": snippet if isinstance(snippet, str) else "",
                "domain": host,
                "source_type": source_type_for_url(url, ats_domains, platform_domains),
                "originating_query": query.query,
            }
        )
    return candidates


async def discover(
    tinyfish: object,
    request: SearchRequest,
    profile: Profile,
    *,
    config_path: str | Path,
) -> tuple[list[dict], list[Exception], int]:
    """Run the planned live searches and return candidates, failures, and search count."""

    domains = load_source_domains(config_path)
    ats_domains = domains["ats"]
    platform_domains = domains["platform"]
    queries = plan_discovery_queries(
        request,
        profile,
        ats_domains=ats_domains,
        platform_domains=platform_domains,
    )

    candidates: list[dict] = []
    failures: list[Exception] = []
    seen: set[str] = set()
    searches = 0
    for query in queries:
        try:
            data = await tinyfish.search(
                query.query,
                purpose=query.purpose,
                location=query.location or "IN",
                include_domains=query.include_domains,
                exclude_domains=query.exclude_domains,
            )
            searches += 1
            for candidate in parse_candidates(
                data,
                query,
                ats_domains,
                platform_domains,
            ):
                if candidate["url"] not in seen:
                    seen.add(candidate["url"])
                    candidates.append(candidate)
        except Exception as exc:
            failures.append(exc)
    return candidates, failures, searches
