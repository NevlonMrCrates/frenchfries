"""Export route."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.searches import _orchestrator
from app.stages.s7_export import listings_to_csv, listings_to_json

router = APIRouter(prefix="/api/searches", tags=["export"])


@router.get(
    "/{run_id}/export",
    summary="Download listings as CSV or JSON",
    response_model=None,
)
async def export_search(
    run_id: str,
    export_format: Literal["csv", "json"] = Query(..., alias="format"),
) -> JSONResponse | PlainTextResponse:
    """JSON is a list of listings. CSV uses the full listing schema."""
    snapshot = _orchestrator().snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if export_format == "json":
        return JSONResponse(content=listings_to_json(snapshot.listings))
    return PlainTextResponse(
        listings_to_csv(snapshot.listings),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="search-{run_id}.csv"'},
    )
