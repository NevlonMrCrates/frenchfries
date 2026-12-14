"""Environment and the budget defaults from SPECS.md sections 11 and 12."""

from __future__ import annotations

import os

from pydantic import BaseModel, ConfigDict, Field, ValidationError

SEARCH_QUERIES_PER_RUN = 10
PAGES_FETCHED_PER_RUN = 40
VERIFICATION_FETCHES_PER_RUN = 20
DEFAULT_MAX_AGENT_RUNS = 4
FETCH_BATCH_CONCURRENCY = 2
AGENT_CONCURRENCY = 2
GROK_CONCURRENCY = 5
SEARCH_TIMEOUT_SECONDS = 15
FETCH_TIMEOUT_SECONDS = 30
AGENT_TIMEOUT_SECONDS = 90
RUN_TIMEOUT_SECONDS = 180
MAX_RETRIES = 2


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tinyfish_api_key: str = Field(min_length=1, repr=False)
    xai_api_key: str = Field(default="", repr=False)
    xai_model: str = Field(default="")
    db_path: str = Field(default="data/internship.sqlite", min_length=1)
    max_agent_runs: int = Field(ge=0)


def load_settings() -> Settings:
    """Read process environment. Does not open a dotenv file and does not log values."""

    def required(name: str) -> str:
        value = os.environ.get(name, "").strip()
        if value == "":
            raise ValueError(f"{name} is not set")
        return value

    raw_runs = os.environ.get("MAX_AGENT_RUNS", "").strip()
    if raw_runs == "":
        max_agent_runs: object = DEFAULT_MAX_AGENT_RUNS
    else:
        max_agent_runs = raw_runs

    try:
        return Settings(
            tinyfish_api_key=required("TINYFISH_API_KEY"),
            xai_api_key=os.environ.get("XAI_API_KEY", "").strip(),
            xai_model=os.environ.get("XAI_MODEL", "").strip(),
            db_path=os.environ.get("DB_PATH", "data/internship.sqlite").strip() or "data/internship.sqlite",
            max_agent_runs=max_agent_runs,
        )
    except ValidationError as exc:
        fields = ", ".join(str(err["loc"][0]) for err in exc.errors())
        raise ValueError(f"invalid settings: {fields}") from None
