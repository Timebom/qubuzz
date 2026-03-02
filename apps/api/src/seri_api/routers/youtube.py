"""YouTube search and video information endpoints."""

from fastapi import APIRouter, HTTPException, Query
from seri_search.youtube import YouTubeSearch
from seri_utils.models import SearchData
from seri_utils.rate_limit import RateLimiter

router = APIRouter(prefix="/youtube", tags=["YouTube"])
rate_limiter = RateLimiter()


@router.get("/search")
@rate_limiter.limit()
async def search_youtube(
    q: str = Query(..., min_length=1, max_length=200),
    max_results: int = Query(default=10, ge=1, le=50),
    user_id: int | None = None
):
    """Search YouTube videos."""
    try:
        youtube = YouTubeSearch()
        results = youtube.search(SearchData(query=q, max_results=max_results, user_id=user_id))

        return {
            "query": q,
            "total_results": len(results["items"]),
            "results": results,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/video-details/{video_id}")
@rate_limiter.limit()
async def get_video_details(video_id: str, user_id: int | None = None):
    """Get detailed information about a specific video."""
    try:
        youtube = YouTubeSearch()
        video = youtube.get_video_details(video_id=video_id, user_id=user_id)

        if not video:
            raise HTTPException(status_code=404, detail="Video not found")

        return video

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/channel/{channel_id}")
@rate_limiter.limit()
async def get_channel_info(channel_id: str, user_id: int | None = None):
    """Get YouTube channel information."""
    try:
        youtube = YouTubeSearch()
        channel = youtube.get_channel_info(channel_id=channel_id, user_id=user_id)

        if not channel:
            raise HTTPException(status_code=404, detail="Channel not found")

        return channel

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
