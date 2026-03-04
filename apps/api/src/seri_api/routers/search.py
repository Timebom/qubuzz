"""
Unified search endpoints integrating all SERI search capabilities.
"""
import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from seri_db.sqlite_manager import manager
from seri_search.smart_search import SmartSearch
from seri_utils.models import SearchResult, SourceType
from seri_utils.rate_limit import RateLimiter
from seri_utils.response import format_search_results

from seri_api.services.ai_services import ai_service
from seri_api.utils.token import create_token_manager

token_manager = create_token_manager()
searcher = SmartSearch()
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
    user_id: int | None = Field(default=None, ge=1)

class PageContentRequest(BaseModel):
    """Request body for content fetching endpoints."""
    url: str
    prefer_markdown: bool = True
    timeout_sec: int = 18
    focus: str | None = None

class PageContentResponse(BaseModel):
    """Standardized response for single-page content requests."""
    url: str
    final_url: str | None = None
    title: str | None = None
    plain_text: str | None = None
    markdown: str | None = None
    selected_content: str | None = None
    status: str                                # success | timeout | error | blocked | not_found | parse_failed | no_content | generation_failed
    error_message: str | None = None
    from_cache: bool = False
    fetched_at: int | None = None         # unix timestamp if freshly fetched
    summarize_markdown: str | None = None
    key_points: list[str] | None = None

class PageSummaryRequest(BaseModel):
    url: str
    max_length: int = 10000
    force_regenerate: bool = False
    focus: str | None = None

class PageSummaryResponse(BaseModel):
    url: str
    status: str                          # "success", "not_found", "no_content", "generation_failed"
    source_markdown: str | None = None
    summarize_markdown: str | None = None
    key_points: list[str] | None = None
    from_cache: bool = False
    generated_at: int | None = None   # unix timestamp when summary was created

@router.get("/search")
@rate_limiter.limit()
async def search_get(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(default=10, ge=1, le=100),
    user_id: int | None = None
) -> SearchResponse:
    """
    Unified search across all configured sources.

    Returns aggregated results with trust scores and source attribution.
    """
    try:
        start_time = time.time()
        # Execute search

        results = searcher.smart_search(
            query=q,
            max_results=max_results,
            user_id=user_id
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
    use_ranking: bool = True,
    user_id: int | None = None
) -> SearchResponse:
    """
    Unified advanced search that rerank the result across all configured sources.

    Returns aggregated results with trust scores and source attribution.
    """
    try:
        start_time = time.time()

        # Execute search

        results = searcher.advanced_smart_search(
            query=q,
            max_results=max_results,
            use_ranking=use_ranking,
            user_id=user_id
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


@router.get("/auto-search")
@rate_limiter.limit()
async def auto_search_get(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(default=10, ge=1, le=100),
    include_web: bool = Query(default=True),
    include_images: bool = Query(default=False),
    include_videos: bool = Query(default=False),
    include_wiki: bool = Query(default=False),
    user_id: int | None = None
) -> dict[str, Any]:
    """
    Auto-detecting search endpoint: routes to dictionary, math, or full smart search based on query type.
    Use include_* flags to force inclusion of web/images/videos/wiki (may override auto-detection).
    """
    try:
        start_time = time.time()

        result = searcher.auto_search(
            query=q,
            max_results=max_results,
            include_web=include_web,
            include_images=include_images,
            include_videos=include_videos,
            include_wiki=include_wiki,
            user_id=user_id,
        )
        result["execution_time"] = round(time.time() - start_time, 3)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Auto search failed: {str(e)}") from e

@router.post("/search")
@rate_limiter.limit()
async def search_post(user_search: SearchRequest) -> SearchResponse:
    """
    POST version of search endpoint for complex queries.

    Allows more structured search parameters via user_search body.
    """
    return await search_get(
        q=user_search.query,
        max_results=user_search.max_results,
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

        result = searcher.get_page_content_lazy(
            url=page_content.url,
            # user_id=None,           # can pass real user_id if you have auth context
        )

        if not result:
            raise HTTPException(status_code=404, detail="Page could not be processed")

        if not result or result.get("status") != "success":
            return PageContentResponse(
                url=page_content.url,
                status="no_content" if not result else result.get("status", "error"),
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 3. Get markdown (fallback to plain_text if markdown missing)
        markdown = result.get("markdown") or result.get("plain_text", "")
        if not markdown.strip():
            return PageContentResponse(
                url=page_content.url,
                status="no_content",
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 4. Generate summary using AI
        summary_result = await ai_service.summarize_markdown(
            markdown_text=markdown,
            max_length=1300,           # adjust as needed (~200-300 words)
            focus=page_content.focus,
            include_key_points=True
        )

        if not summary_result or not summary_result.get("summary"):
            return PageContentResponse(
                url=page_content.url,
                status="generation_failed",
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 5. Save to database
        saved = manager.save_summary(
            url=page_content.url,
            summarize_markdown=summary_result["summary"],
            key_points=summary_result.get("key_points", [])
        )

        # 6. Return result
        return PageContentResponse(
            url=result['url'],
            final_url=result['final_url'],
            title=result['title'],
            plain_text=result['plain_text'],
            markdown=result['markdown'],
            selected_content=result['selected_content'],
            status=result['status'] or 'success',
            error_message=result['error_message'],
            from_cache=result['from_cache'],
            fetched_at=result['fetched_at'],
            summarize_markdown=summary_result.get('summary', '') if saved else None,
            key_points=summary_result.get('key_points', []) if saved else None
        )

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
) -> PageContentResponse:
    """
    **Flexible content fetch** — frontend/user can control depth & page limit.

    Use this endpoint when user wants more context (e.g. "Read full article", "Extract section").
    Supports shallow following of links when max_depth ≥ 1.
    """
    try:

        result = searcher.get_page_content(
            url=page_content.url,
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

@router.post("/page-summary-markdown", response_model=PageSummaryResponse)
@rate_limiter.limit()
async def get_page_summary_markdown(
    page_summary: PageSummaryRequest,
):
    """
    Get AI-generated markdown summary for a given URL.

    - If summary exists in DB → returns cached version (unless force_regenerate=true)
    - If not → fetches page content → generates summary → saves to DB → returns it
    """
    try:
        # 1. Check if summary already exists
        cached_summary = manager.get_summary(page_summary.url)

        if cached_summary and not page_summary.force_regenerate:
            return PageSummaryResponse(
                url=page_summary.url,
                status="success",
                source_markdown=cached_summary['source_markdown'],
                summarize_markdown=cached_summary["summarize_markdown"],
                key_points=cached_summary["key_points"],
                from_cache=True
            )

        # 2. No cache or forced → fetch page content first

        # Use lazy version for faster response (single page, short timeout)
        result = searcher.get_page_content_lazy(url=page_summary.url)

        if not result or result.get("status") != "success":
            return PageSummaryResponse(
                url=page_summary.url,
                status="no_content" if not result else result.get("status", "error"),
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 3. Get markdown (fallback to plain_text if markdown missing)
        markdown = result.get("markdown") or result.get("plain_text", "")
        if not markdown.strip():
            return PageSummaryResponse(
                url=page_summary.url,
                status="no_content",
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 4. Generate summary using AI
        summary_result = await ai_service.summarize_markdown(
            markdown_text=markdown,
            max_length=page_summary.max_length,           # adjust as needed (~200-300 words)
            focus=page_summary.focus,
            include_key_points=True
        )

        if not summary_result or not summary_result.get("summary"):
            return PageSummaryResponse(
                url=page_summary.url,
                status="generation_failed",
                source_markdown=result['markdown'],
                summarize_markdown=None,
                key_points=None,
                from_cache=False
            )

        # 5. Save to database
        saved = manager.save_summary(
            url=page_summary.url,
            summarize_markdown=summary_result["summary"],
            key_points=summary_result.get("key_points", [])
        )

        # 6. Return result
        return PageSummaryResponse(
            url=page_summary.url,
            status="success",
            source_markdown=result['markdown'],
            summarize_markdown=summary_result["summary"],
            key_points=summary_result.get("key_points"),
            from_cache=False,
            generated_at=int(datetime.now(UTC).timestamp()) if saved else None
        )

    except Exception as e:
        # logger.error(f"Error in page-summary-markdown for {url}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process summary request: {str(e)}"
        ) from e
