"""
Unified search endpoints integrating all SERI search capabilities.
"""
import time

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from seri_search.smart_search import SmartSearch
from seri_utils.models import SearchResult, SourceType
from seri_utils.rate_limit import RateLimiter
from seri_utils.response import format_search_results

from seri_api.utils.token import create_token_manager

token_manager = create_token_manager()
router = APIRouter()
rate_limiter = RateLimiter()


class SearchResponse(BaseModel):
    """Search response model."""
    query: str
    total_results: int
    sources: list[str]
    results: list[SearchResult]
    execution_time: float


class SearchRequest(BaseModel):
    """Search request model for POST endpoint."""
    query: str = Field(..., min_length=1, max_length=500)
    max_results: int = Field(default=10, ge=1, le=100)
    sources: list[str] | None = Field(
        default=None,
        description="Specific sources to search (google, wikipedia, youtube, duckduckgo)",
    )

class PageContentRequest(BaseModel):
    """Request body for content fetching endpoints."""
    url: str = Field(..., min_length=8, max_length=2048, description="URL of the page to fetch")
    prefer_markdown: bool = Field(default=True, description="Prefer markdown over plain text when available")
    timeout_sec: int = Field(default=18, ge=8, le=45, description="Maximum time to wait for fetch & parse")


class PageContentResponse(BaseModel):
    """Standardized response for single-page content requests."""
    url: str
    final_url: str | None = None
    title: str | None = None
    plain_text: str | None = None
    markdown: str | None = None
    selected_content: str | None = None
    status: str                                # success | timeout | error | blocked | not_found | parse_failed | no_content
    error_message: str | None = None
    from_cache: bool = False
    fetched_at: int | None = None         # unix timestamp if freshly fetched

@router.get("/search")
@rate_limiter.limit()
async def search_get(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(default=10, ge=1, le=100),
) -> SearchResponse:
    """
    Unified search across all configured sources.

    Returns aggregated results with trust scores and source attribution.
    """
    try:
        start_time = time.time()
        # Execute search
        searcher = SmartSearch()
        results = await searcher.smart_search(
            query=q,
            max_results=max_results,
        )

        execution_time = time.time() - start_time

        # Format response
        formatted_results = format_search_results(results)

        return SearchResponse(
            query=q,
            total_results=len(formatted_results),
            sources=[r.source for r in formatted_results],
            results=formatted_results,
            execution_time=round(execution_time, 3),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}") from e


@router.get("/advanced-search")
@rate_limiter.limit()
async def advance_search(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(default=10, ge=1, le=100),
    use_ranking: bool = True
) -> SearchResponse:
    """
    Unified advanced search that rerank the result across all configured sources.

    Returns aggregated results with trust scores and source attribution.
    """
    try:
        start_time = time.time()

        # Execute search
        searcher = SmartSearch()
        results = await searcher.advanced_smart_search(
            query=q,
            max_results=max_results,
            use_ranking=use_ranking
        )

        execution_time = time.time() - start_time

        # Format response
        formatted_results = format_search_results(results)

        return SearchResponse(
            query=q,
            total_results=len(formatted_results),
            sources=[r.source for r in formatted_results],
            results=formatted_results,
            execution_time=round(execution_time, 3),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}") from e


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
    )


@router.get("/search/{source}")
@rate_limiter.limit()
async def search_specific_source(
    source: SourceType = SourceType.GOOGLE,
    q: str = Query(..., min_length=1, max_length=500),
    max_results: int = Query(default=10, ge=1, le=100),
):
    """Search a specific source only."""
    return await search_get(q=q, max_results=max_results)

@router.post("/content/lazy")
@rate_limiter.limit()   # stricter rate limit — protects against abuse
async def get_lazy_page_content(
    page_content: PageContentRequest
) -> PageContentResponse:
    """
    **Lazy / strict version** — fetches only the exact requested page.

    - max_depth = 0
    - max_pages = 1
    - shorter timeout (usually ~12–14s)
    - recommended when user clicks "Read summary" or wants quick preview
    """
    try:
        searcher = SmartSearch()
        result = await searcher.get_page_content_lazy(
            url=page_content.url,
            # user_id=None,           # can pass real user_id if you have auth context
        )

        if not result:
            raise HTTPException(status_code=404, detail="Page could not be processed")

        return PageContentResponse(**result)

    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Content fetch failed: {str(e)[:180]}"
        ) from e

@router.post("/content")
@router.post("/content/full")
@rate_limiter.limit()
async def get_page_content(
    page_content: PageContentRequest,
    max_depth: int = Query(default=0, ge=0, le=2, description="Allow shallow crawl (0 = only page, 1–2 = follow some links)"),
    max_pages: int = Query(default=1, ge=1, le=8, description="Max pages to fetch if depth > 0")
) -> PageContentResponse:
    """
    **Flexible content fetch** — frontend/user can control depth & page limit.

    Use this endpoint when user wants more context (e.g. "Read full article", "Extract section").
    Supports shallow following of links when max_depth ≥ 1.
    """
    try:
        searcher = SmartSearch()
        result = await searcher.get_page_content(
            url=page_content.url,
            max_depth=max_depth,
            max_pages=max_pages,
            prefer_markdown=page_content.prefer_markdown,
            timeout_sec=page_content.timeout_sec,
        )

        if not result:
            raise HTTPException(status_code=404, detail="Page could not be processed")

        return PageContentResponse(**result)

    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Content fetch failed: {str(e)[:180]}"
        ) from e
