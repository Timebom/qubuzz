"""Response formatting utilities for consistent API outputs."""
from typing import Any


def format_search_results(results: list[Any]) -> list[dict[str, Any]]:
    """
    Format search results into consistent API response structure.

    Args:
        results: list of SearchResult dataclass instances

    Returns:
        List of dictionaries with standardized fields
    """
    formatted = []

    for result in results:
        formatted.append({
            "title": result.title,
            "url": result.url,
            "snippet": result.snippet,
            "source": result.source,
            "trust_score": result.trust_score,
            "result_type": result.result_type.value if hasattr(result, "result_type") else "web",
            "metadata": getattr(result, "metadata", {}),
        })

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
