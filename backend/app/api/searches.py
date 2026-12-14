"""Search routes."""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse

from app.models.profile import SearchRequest
from app.models.run import SearchAccepted, SearchSnapshot
from app.orchestrator import SearchOrchestrator
from app.config import load_settings
import asyncio
import json
from datetime import datetime, timezone

router = APIRouter(prefix="/api/searches", tags=["searches"])

_ORCHESTRATOR: SearchOrchestrator | None = None


def _orchestrator() -> SearchOrchestrator:
    global _ORCHESTRATOR
    if _ORCHESTRATOR is None:
        try:
            settings = load_settings()
            _ORCHESTRATOR = SearchOrchestrator(
                settings.tinyfish_api_key,
                settings.xai_api_key,
                settings.xai_model,
            )
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=f"Missing server setting: {exc}") from exc
    return _ORCHESTRATOR


@router.post(
    "",
    response_model=SearchAccepted,
    status_code=202,
    summary="Start a run",
)
async def start_search(body: SearchRequest, background_tasks: BackgroundTasks) -> SearchAccepted:
    """Validate the profile and start a live search run."""
    orchestrator = _orchestrator()
    run_id = orchestrator.start(body)
    background_tasks.add_task(orchestrator.run, run_id, body)
    return SearchAccepted(run_id=run_id)


@router.get(
    "/{run_id}/events",
    summary="SSE progress and results",
    response_class=StreamingResponse,
)
async def search_events(run_id: str) -> StreamingResponse:
    if _orchestrator().snapshot(run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    """Stream SearchEvent values: stage_started, source_found, listing_added,
    listing_updated, source_failed, stats, run_completed.
    """
    async def stream():
        seen = 0
        while True:
            values = _orchestrator().event_values(run_id)
            while seen < len(values):
                yield f"event: {values[seen].get('event', 'message')}\ndata: {json.dumps(values[seen])}\n\n"
                seen += 1
            snapshot = _orchestrator().snapshot(run_id)
            if snapshot is not None and snapshot.state.value != "running":
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get(
    "/{run_id}",
    response_model=SearchSnapshot,
    summary="Current snapshot",
)
async def search_snapshot(run_id: str) -> SearchSnapshot:
    snapshot = _orchestrator().snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return snapshot


@router.delete(
    "/{run_id}",
    status_code=204,
    summary="Cancel a run",
)
async def cancel_search(run_id: str) -> None:
    _orchestrator().cancel(run_id)
