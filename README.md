# Internship Finder

Contracts only. Search, extraction, ranking, and export are not implemented. This app does not return listings.

The specification is [SPECS.md](SPECS.md).

## Setup

Copy `.env.example` to `.env` and fill it in locally. Do not commit `.env`.

| Variable | Purpose |
| --- | --- |
| `TINYFISH_API_KEY` | TinyFish Search, Fetch, and Agent |
| `XAI_API_KEY` | xAI API |
| `XAI_MODEL` | Model id from the xAI console |
| `DB_PATH` | SQLite file path |
| `MAX_AGENT_RUNS` | Agent-run budget. Default in the spec is 4 |

The backend package is `backend/app`. Put `backend` on `PYTHONPATH` before importing `app`. Frontend API types live in `frontend/src/types/api.ts`.

## What works

Request models reject non-http URLs, localhost, and non-public IP hosts. The HTTP routes exist and respond with `501` until the pipeline is built. No TinyFish or Grok call is made.
