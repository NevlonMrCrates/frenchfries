"""FastAPI application. Routes validate shapes and do not run the pipeline."""

from fastapi import FastAPI

from app.api.export import router as export_router
from app.api.searches import router as searches_router

app = FastAPI(title="Internship Finder", version="0.1.0")
app.include_router(searches_router)
app.include_router(export_router)
