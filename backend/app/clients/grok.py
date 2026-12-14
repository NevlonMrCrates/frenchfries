"""xAI Grok structured-output REST client."""

from __future__ import annotations

import json
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

REQUEST_TIMEOUT_SECONDS = 30
REPAIR_RETRIES = 1
TEMPERATURE = 0

GROK_CHAT_URL = "https://api.x.ai/v1/chat/completions"
T = TypeVar("T", bound=BaseModel)


class GrokClient:
    def __init__(self, api_key: str, model: str, timeout: float = REQUEST_TIMEOUT_SECONDS) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def structured(self, system: str, user: str, model_type: type[T]) -> T:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": TEMPERATURE,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": model_type.__name__,
                    "schema": model_type.model_json_schema(),
                    "strict": True,
                },
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(REPAIR_RETRIES + 1):
                try:
                    response = await client.post(
                        GROK_CHAT_URL,
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
                    content = data["choices"][0]["message"]["content"]
                    parsed = json.loads(content) if isinstance(content, str) else content
                    return model_type.model_validate(parsed)
                except (httpx.HTTPError, KeyError, json.JSONDecodeError, ValidationError) as exc:
                    if attempt >= REPAIR_RETRIES:
                        raise
                    payload["messages"].append({
                        "role": "user",
                        "content": (
                            "Repair the previous response. Return only valid JSON conforming to "
                            f"the {model_type.__name__} schema. Error: {exc}"
                        ),
                    })
        raise RuntimeError("Grok structured output failed")
