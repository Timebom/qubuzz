"""Cache management endpoints for monitoring and control."""
from fastapi import APIRouter, HTTPException
from seri_db.cache_manager import CacheManager
from seri_utils.rate_limit import RateLimiter

router = APIRouter(prefix="/cache", tags=["Cache"])
rate_limiter = RateLimiter()


@router.get("/info")
@rate_limiter.limit()
async def get_cache_info():
    """Get detailed cache statistics."""
    try:
        manager = CacheManager()
        info = manager.get_cache_info()
        return info

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/clear")
@rate_limiter.limit()
async def clear_cache():
    """Clear all cached data (requires authentication in production)."""
    try:
        manager = CacheManager()
        result = manager.clear_all()
        return {"status": "success", "message": "Cache cleared", "details": result}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/vacuum")
@rate_limiter.limit()
async def vacuum_cache():
    """Optimize database with VACUUM and ANALYZE."""
    try:
        manager = CacheManager()
        result = manager.vacuum()
        return {"status": "success", "message": "Cache optimized", "details": result}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
