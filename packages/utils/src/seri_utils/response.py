"""Response formatting utilities for consistent API outputs."""

from typing import Any

from .models import ResultType, SearchResult


def format_search_results(results: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Format search results into consistent API response structure.

    Args:
        results: list of SearchResult dataclass instances

    Returns:
        List of dictionaries with standardized fields
    """
    formatted = []
    # Convert SmartSearch results to CLI SearchResult format
    for category, category_results in results.items():
        for sr in category_results:
            # Determine result type based on category
            if category == "videos":
                result_type = ResultType.VIDEOS
            elif category == "wiki":
                result_type = ResultType.WIKI
            else:  # "web", "images", "academic"
                result_type = ResultType.WEB

            formatted.append(
                SearchResult(
                    title=sr.title,
                    url=sr.url,
                    snippet=sr.snippet,
                    domain=sr.domain or "",
                    source=sr.source,
                    result_type=result_type,
                    trust_score=sr.trust_score,
                    metadata={"domain": sr.domain, "published_at": sr.published_at},
                )
            )

    return formatted


def success_response(data: Any, message: str = "Success") -> dict[str, Any]:
    """Standard success response wrapper."""
    return {
        "status": "success",
        "message": message,
        "data": data,
    }


def error_response(error: str, detail: str = "") -> dict[str, Any]:
    """Standard error response wrapper."""
    return {
        "status": "error",
        "error": error,
        "detail": detail,
    }
