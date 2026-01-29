"""
FastAPI main application entry point for SERI API.
Handles application lifecycle, middleware, and router registration.
"""
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .routers import cache, health, search, wikipedia, youtube


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan handler for startup/shutdown events."""
    # Startup
    print(f"SERI API v{settings.VERSION} starting...")
    print(f"Environment: {settings.ENVIRONMENT}")

    yield

    # Shutdown
    print("SERI API shutting down...")


def create_app() -> FastAPI:
    """Factory function to create and configure FastAPI application."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        description="Intelligent Search Engine Retrieval Intelligence API",
        version=settings.VERSION,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # CORS Middleware - allows frontend access
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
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
                "detail": str(exc) if settings.DEBUG else "An error occurred",
            },
        )

    # Register routers
    app.include_router(health.router, prefix="/api/v1", tags=["Health"])
    app.include_router(search.router, prefix="/api/v1", tags=["Search"])
    app.include_router(cache.router, prefix="/api/v1", tags=["Cache"])
    app.include_router(wikipedia.router, prefix="/api/v1", tags=["Wikipedia"])
    app.include_router(youtube.router, prefix="/api/v1", tags=["YouTube"])

    return app


# Application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=settings.WORKERS if not settings.DEBUG else 1,
    )
