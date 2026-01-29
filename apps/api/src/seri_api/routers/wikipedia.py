"""Wikipedia-specific endpoints with enhanced functionality."""

from fastapi import APIRouter, HTTPException, Query
from seri_search.wikipedia import WikipediaSearch

from ..utils.rate_limit import RateLimiter

router = APIRouter()
rate_limiter = RateLimiter()


@router.get("/wikipedia/article/{title}")
@rate_limiter.limit()
async def get_wikipedia_article(
    title: str,
    lang: str = Query(default="en", max_length=5),
):
    """Fetch full Wikipedia article by title."""
    try:
        wiki = WikipediaSearch()
        article = await wiki.get_article(title=title, language=lang)

        if not article:
            raise HTTPException(status_code=404, detail="Article not found")

        return article

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/wikipedia/summary/{title}")
@rate_limiter.limit()
async def get_wikipedia_summary(
    title: str,
    lang: str = Query(default="en", max_length=5),
    sentences: int = Query(default=3, ge=1, le=10),
):
    """Get Wikipedia article summary."""
    try:
        wiki = WikipediaSearch()
        summary = await wiki.get_summary(
            title=title,
            language=lang,
            sentences=sentences,
        )

        return {"title": title, "summary": summary}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/wikipedia/categories/{title}")
@rate_limiter.limit()
async def get_wikipedia_categories(
    title: str,
    lang: str = Query(default="en", max_length=5),
):
    """Get categories for a Wikipedia article."""
    try:
        wiki = WikipediaSearch()
        categories = await wiki.get_categories(title=title, language=lang)

        return {"title": title, "categories": categories}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
