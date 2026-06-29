"""
Task 4 — Analytical REST API over the medical Telegram data warehouse.

Run with:  uvicorn api.main:app --reload
Docs at:   http://127.0.0.1:8000/docs
"""

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from sqlalchemy.orm import Session

from api import queries
from api.database import get_db
from api.schemas import (
    ChannelActivityResponse,
    MessageSearchResponse,
    TopProductsResponse,
    VisualContentResponse,
)

app = FastAPI(
    title="Medical Telegram Warehouse API",
    description=(
        "Analytical REST API over the medical/pharmaceutical Telegram data "
        "warehouse built for the 10 Academy Week 8 challenge. Reads from the "
        "dbt-built star schema (dim_channels, dim_dates, fct_messages, "
        "fct_image_detections)."
    ),
    version="1.0.0",
)


@app.get("/", include_in_schema=False)
def root():
    return {"message": "Medical Telegram Warehouse API — see /docs for available endpoints."}


@app.get(
    "/api/reports/top-products",
    response_model=TopProductsResponse,
    summary="Most frequently mentioned terms/products",
    description=(
        "Returns the most frequently occurring words across all scraped message "
        "text, used as a simple keyword-frequency proxy for 'top products'. "
        "This is a heuristic word count after stopword removal — not a trained "
        "NER or product-extraction model (see the project report for this "
        "limitation)."
    ),
    tags=["Reports"],
)
def top_products(
    limit: int = Query(10, ge=1, le=100, description="Number of top terms to return"),
    db: Session = Depends(get_db),
):
    results = queries.get_top_products(db, limit=limit)
    return {"limit": limit, "results": results}


@app.get(
    "/api/channels/{channel_name}/activity",
    response_model=ChannelActivityResponse,
    summary="Posting activity and trends for a channel",
    description=(
        "Returns aggregate stats (message count, views, forwards, media "
        "share) and a recent daily posting trend for a single Telegram "
        "channel."
    ),
    tags=["Channels"],
)
def channel_activity(
    channel_name: str = Path(..., description="Telegram channel username, e.g. CheMed123"),
    db: Session = Depends(get_db),
):
    result = queries.get_channel_activity(db, channel_name)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Channel '{channel_name}' not found.")
    return result


@app.get(
    "/api/search/messages",
    response_model=MessageSearchResponse,
    summary="Search messages by keyword",
    description="Case-insensitive search for messages whose text contains the given query string.",
    tags=["Search"],
)
def search_messages(
    query: str = Query(..., min_length=1, description="Keyword to search for, e.g. 'paracetamol'"),
    limit: int = Query(20, ge=1, le=100, description="Maximum number of results to return"),
    db: Session = Depends(get_db),
):
    results = queries.search_messages(db, query=query, limit=limit)
    return {"query": query, "limit": limit, "count": len(results), "results": results}


@app.get(
    "/api/reports/visual-content",
    response_model=VisualContentResponse,
    summary="Visual content statistics across channels",
    description=(
        "Returns the YOLOv8 image-classification breakdown (promotional / "
        "product_display / lifestyle / other) overall and per channel, "
        "from fct_image_detections."
    ),
    tags=["Reports"],
)
def visual_content_report(db: Session = Depends(get_db)):
    return queries.get_visual_content_stats(db)
