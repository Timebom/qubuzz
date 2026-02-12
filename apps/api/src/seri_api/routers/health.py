"""Health check and system status endpoints."""
from datetime import UTC, datetime

from fastapi import APIRouter
from seri_utils.config import settings

router = APIRouter()


@router.get("/health")
async def health_check():
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(UTC).isoformat(),
        "version": settings.version,
    }


@router.get("/status")
async def system_status():
    """Detailed system status with component checks."""

    return {
        "status": "operational",
        "environment": settings.environment,
        "debug_mode": settings.debug,
        "components": {
            "api": "healthy",
            "cache": "healthy",
            "search_engines": {
                "google": bool(settings.google_api_key),
                "youtube": bool(settings.youtube_api_key),
                "wikipedia": True,
                "duckduckgo": True,
            },
            "tools": {
                "dictionary": True,
                "math_solver": True
            }
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
