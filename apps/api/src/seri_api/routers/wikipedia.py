"""Wikipedia-specific endpoints with enhanced functionality."""

from fastapi import APIRouter, HTTPException, Query
from seri_search.wikipedia import WikipediaSearch
from seri_utils.rate_limit import RateLimiter

router = APIRouter()
rate_limiter = RateLimiter()


@router.get("/wikipedia/article/{title}")
@rate_limiter.limit()
async def get_wikipedia_article(
    title: str,
):
    """Fetch full Wikipedia article by title."""
    try:
        wiki = WikipediaSearch()
        article = wiki.get_article(title=title)

        if not article:
            raise HTTPException(status_code=404, detail="Article not found")

        return article

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/wikipedia/summary/{title}")
@rate_limiter.limit()
async def get_wikipedia_summary(
    title: str,
    sentences: int = Query(default=3, ge=1, le=10),
):
    """Get Wikipedia article summary."""
    try:
        wiki = WikipediaSearch()
        summary = wiki.get_summary(
            title=title,
            sentences=sentences,
        )

        return {"title": title, "summary": summary}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/wikipedia/categories/{title}")
@rate_limiter.limit()
async def get_wikipedia_categories(
    title: str,
    max_results: int = 10,
):
    """Get categories for a Wikipedia article."""
    try:
        wiki = WikipediaSearch()
        categories = wiki.get_categories(title=title, limit=max_results)

        return {"title": title, "categories": categories}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
