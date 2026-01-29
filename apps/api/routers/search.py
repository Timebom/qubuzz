"""
Unified search endpoints integrating all SERI search capabilities.
"""
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ....packages.search.src.smart_search import SmartSearch
from ..utils.rate_limit import RateLimiter
from ..utils.response import format_search_results

router = APIRouter()
rate_limiter = RateLimiter()


class SearchResponse(BaseModel):
    """Search response model."""
    query: str
    total_results: int
    sources: list[str]
    results: list[dict]
    execution_time: float


class SearchRequest(BaseModel):
    """Search request model for POST endpoint."""
    query: str = Field(..., min_length=1, max_length=500)
    max_results: int = Field(default=10, ge=1, le=100)
    sources: Optional[list[str]] = Field(
        default=None,
        description="Specific sources to search (google, wikipedia, youtube, duckduckgo)",
    )


@router.get("/search")
@rate_limiter.limit()
async def search_get(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(default=10, ge=1, le=100),
    sources: Optional[str] = Query(
        default=None,
        description="Comma-separated sources: google,wikipedia,youtube,duckduckgo",
    ),
) -> SearchResponse:
    """
    Unified search across all configured sources.

    Returns aggregated results with trust scores and source attribution.
    """
    try:
        import time
        start_time = time.time()

        # Parse sources
        source_list = sources.split(",") if sources else None

        # Execute search
        searcher = SmartSearch()
        results = await searcher.search(
            query=q,
            max_results=max_results,
            sources=source_list,
        )

        execution_time = time.time() - start_time

        # Format response
        formatted_results = format_search_results(results)

        return SearchResponse(
            query=q,
            total_results=len(formatted_results),
            sources=list(set(r.get("source", "unknown") for r in formatted_results)),
            results=formatted_results,
            execution_time=round(execution_time, 3),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@router.post("/search")
@rate_limiter.limit()
async def search_post(request: SearchRequest) -> SearchResponse:
    """
    POST version of search endpoint for complex queries.

    Allows more structured search parameters via request body.
    """
    return await search_get(
        q=request.query,
        max_results=request.max_results,
        sources=",".join(request.sources) if request.sources else None,
    )


@router.get("/search/{source}")
@rate_limiter.limit()
async def search_specific_source(
    source: Literal["google", "wikipedia", "youtube", "duckduckgo"],
    q: str = Query(..., min_length=1, max_length=500),
    max_results: int = Query(default=10, ge=1, le=100),
):
    """Search a specific source only."""
    return await search_get(q=q, max_results=max_results, sources=source)
