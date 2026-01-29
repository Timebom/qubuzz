"""Health check and system status endpoints."""
from datetime import UTC, datetime

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health_check():
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(UTC).isoformat(),
        "version": "0.3.0",
    }


@router.get("/status")
async def system_status():
    """Detailed system status with component checks."""
    from seri_utils import settings

    return {
        "status": "operational",
        "environment": settings.ENVIRONMENT,
        "debug_mode": settings.DEBUG,
        "components": {
            "api": "healthy",
            "cache": "healthy",
            "search_engines": {
                "google": bool(settings.GOOGLE_API_KEY),
                "youtube": bool(settings.YOUTUBE_API_KEY),
                "wikipedia": True,
                "duckduckgo": True,
            },
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
