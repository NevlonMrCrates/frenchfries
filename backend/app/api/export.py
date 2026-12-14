"""Export route."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.searches import _orchestrator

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
    """JSON is a list of listings. CSV uses the same fields and escapes cells
    that begin with =, +, -, or @. Neither format is produced yet.
    """
    snapshot = _orchestrator().snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if export_format == "json":
        return JSONResponse(content=[listing.model_dump(mode="json") for listing in snapshot.listings])
    headers = ("id", "search_mode", "company", "role_title", "source_type", "source_url",
               "location", "status", "evidence")
    def safe(value: object) -> str:
        text = str(value)
        if text.startswith(("=", "+", "-", "@")):
            text = "'" + text
        return '"' + text.replace('"', '""') + '"'
    rows = [",".join(headers)]
    for listing in snapshot.listings:
        values = (listing.id, listing.search_mode.value, listing.company, listing.role_title,
                  listing.source_type.value, listing.source_url, listing.location,
                  listing.status.value, listing.evidence)
        rows.append(",".join(safe(value) for value in values))
    return PlainTextResponse("\n".join(rows), media_type="text/csv")
