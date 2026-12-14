# Agent instructions

Follow `SPECS.md`. Where the spec and a preference differ, follow the spec. Where a live API differs from the spec, follow the official docs and record the change in `README.md`.

## Scope of this repo

- Change only this repository.
- Do not push. Commit locally when the user asks.
- Contracts are in place: layout, Pydantic models, and API shapes. Do not add pipeline behaviour that returns invented listings.

## Hard rules

- No hardcoded, mocked, or invented companies, listings, deadlines, stipends, eligibility, or links in the running app. Fixtures belong only under `backend/tests/`.
- The system must work on many different inputs.
- Read and report only. Never log in, apply, register, or bypass a CAPTCHA. A block is reported, never worked around.
- A missing value is `not stated`. An unproven status is `unverified`.
- Grok turns text into typed data. It does not choose control flow.
- Keys stay on the server. Never log API keys or resume text. Commit `.env.example` only.
- Store no personal data beyond the session. Delete resume text when a run ends.
- Render scraped text as text, never as raw HTML.
- Company names never go in `config/sources.yaml`.

## Layout

The backend package is `backend/app`. Run tools with `backend` on `PYTHONPATH`. `frontend/src/types/api.ts` must stay aligned with the Pydantic models and the SSE event names.
