"""
FastAPI main application entry point for SERI API.
Handles application lifecycle, middleware, and router registration.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from seri_utils import settings

from seri_api import routers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan handler for startup/shutdown events."""
    # Startup
    print(f"SERI API v{settings.version} starting...")
    print(f"Environment: {settings.environment}")

    yield

    # Shutdown
    print("SERI API shutting down...")


def create_app() -> FastAPI:
    """Factory function to create and configure FastAPI application."""
    app = FastAPI(
        title=settings.project_name,
        description="Intelligent Search Engine Retrieval Intelligence API",
        version=settings.version,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # CORS Middleware - allows frontend access
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # GZip Middleware - compresses responses > 1KB
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "detail": str(exc) if settings.debug else "An error occurred",
            },
        )

    # Register routers
    app.include_router(routers.health.router, prefix="/api/v1", tags=["Health"])
    app.include_router(routers.search.router, prefix="/api/v1", tags=["Search"])
    app.include_router(routers.cache.router, prefix="/api/v1", tags=["Cache"])
    app.include_router(routers.wikipedia.router, prefix="/api/v1", tags=["Wikipedia"])
    app.include_router(routers.youtube.router, prefix="/api/v1", tags=["YouTube"])
    app.include_router(routers.dictionary.router, prefix="/api/v1", tags=["Dictionary"])
    app.include_router(routers.math.router, prefix="/api/v1", tags=["Math"])
    app.include_router(routers.auth.router, prefix="/api/v1", tags=["Authentication"])


    @app.get("/")
    async def root():
        """Root endpoint"""
        return {
            "message": f"Welcome to {settings.project_name}",
            "version": settings.version,
            "docs": "/docs" if settings.environment == "development" else "Documentation not available in production"
        }

    return app


# Application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        workers=settings.workers if not settings.debug else 1,
    )
