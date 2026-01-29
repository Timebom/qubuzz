"""YouTube search and video information endpoints."""

from fastapi import APIRouter, HTTPException, Query
from seri_search.youtube import YouTubeSearch

from ..utils.rate_limit import RateLimiter

router = APIRouter()
rate_limiter = RateLimiter()


@router.get("/youtube/search")
@rate_limiter.limit()
async def search_youtube(
    q: str = Query(..., min_length=1, max_length=200),
    max_results: int = Query(default=10, ge=1, le=50),
    order: str = Query(default="relevance"),
):
    """Search YouTube videos."""
    try:
        youtube = YouTubeSearch()
        results = youtube.search(
            query=q,
            max_results=max_results
        )

        return {
            "query": q,
            "total_results": len(results),
            "results": results,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/youtube/video/{video_id}")
@rate_limiter.limit()
async def get_video_details(video_id: str):
    """Get detailed information about a specific video."""
    try:
        youtube = YouTubeSearch()
        video = youtube.get_video_details(video_id=video_id)

        if not video:
            raise HTTPException(status_code=404, detail="Video not found")

        return video

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/youtube/channel/{channel_id}")
@rate_limiter.limit()
async def get_channel_info(channel_id: str):
    """Get YouTube channel information."""
    try:
        youtube = YouTubeSearch()
        channel = youtube.get_channel_info(channel_id=channel_id)

        if not channel:
            raise HTTPException(status_code=404, detail="Channel not found")

        return channel

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
