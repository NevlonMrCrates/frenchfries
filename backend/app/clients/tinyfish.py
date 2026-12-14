"""TinyFish REST API client."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx

SEARCH_URL = "https://api.search.tinyfish.ai"
FETCH_URL = "https://api.fetch.tinyfish.ai"
AGENT_RUN_URL = "https://agent.tinyfish.ai/v1/automation/run-sse"
AGENT_RUN_STATUS_URL = "https://agent.tinyfish.ai/v1/runs/{id}"
AGENT_CANCEL_URL = "https://agent.tinyfish.ai/v1/runs/{id}/cancel"

SEARCH_REQUESTS_PER_MINUTE = 30
FETCH_URLS_PER_MINUTE = 150
FETCH_URLS_PER_CALL = 10

AGENT_GOAL_TEMPLATE = (
    "On this careers page, list internship or trainee openings matching {roles}. "
    "Apply location filters if present and follow pagination for at most 3 pages. "
    "For each, return title, location and posting URL. Do not log in, submit anything "
    "or solve a CAPTCHA. If blocked, report blocked."
)


class TinyFishClient:
    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout
        self._headers = {"X-API-Key": api_key, "Accept": "application/json"}

    async def search(
        self,
        query: str,
        *,
        purpose: str | None = None,
        location: str | None = None,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"query": query}
        if purpose is not None:
            params["purpose"] = purpose
        if location is not None:
            params["location"] = location
        if include_domains:
            params["include_domains"] = ",".join(include_domains)
        if exclude_domains:
            params["exclude_domains"] = ",".join(exclude_domains)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(SEARCH_URL, params=params, headers=self._headers)
            response.raise_for_status()
            return response.json()

    async def fetch(self, urls: list[str], *, ttl: int | str = 3600) -> dict[str, Any]:
        if len(urls) > FETCH_URLS_PER_CALL:
            raise ValueError("Fetch accepts at most 10 URLs per call")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                FETCH_URL,
                json={"urls": urls, "ttl": ttl},
                headers={**self._headers, "Content-Type": "application/json"},
            )
            response.raise_for_status()
            return response.json()

    async def run_agent(self, url: str, goal: str, *, browser_profile: str = "lite",
                        output_schema: dict[str, Any] | None = None) -> AsyncIterator[dict[str, Any]]:
        body: dict[str, Any] = {"url": url, "goal": goal, "browser_profile": browser_profile}
        if output_schema is not None:
            body["output_schema"] = output_schema
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, read=None), headers={
            **self._headers, "Content-Type": "application/json",
        }) as client:
            async with client.stream("POST", AGENT_RUN_URL, json=body) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    import json
                    payload = line[5:].strip()
                    if payload:
                        yield json.loads(payload)

    async def agent_status(self, run_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                AGENT_RUN_STATUS_URL.format(id=run_id),
                headers=self._headers,
            )
            response.raise_for_status()
            return response.json()

    async def cancel_agent(self, run_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                AGENT_CANCEL_URL.format(id=run_id),
                headers=self._headers,
            )
            response.raise_for_status()
            return response.json()
