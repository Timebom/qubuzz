"""
Helper Models for the reponses and output.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, StrEnum, auto
from typing import Any
from urllib.parse import urlparse

from .constant import _HIGH_TRUST_SCORE, _MIN_SNIPPET_NUMBER


# Enums
class ResultType(Enum):
    """Result type categories for efficient grouping."""

    WEB = auto()  # auto() is faster than string values
    WIKI = auto()
    VIDEOS = auto()
    IMAGES = auto()
    NEWS = auto()
    MAPS = auto()
    BOOKS = auto()
    ACADEMIC = auto()

    @property
    def display_name(self) -> str:
        """Human-readable name."""
        return self.name.replace("_", " ").title()


class EngineType(Enum):
    GOOGLE = auto()
    DDG = auto()
    WIKIPEDIA = auto()
    YOUTUBE = auto()
    AUTO = auto()

    @property
    def display_name(self) -> str:
        """Human-readable name."""
        return self.name.replace("_", " ").title()


class SourceType(StrEnum):
    GOOGLE = "google"
    DUCKDUCKGO = "duckduckgo"
    WIKIPEDIA = "wikipedia"
    YOUTUBE = "youtube"

    @property
    def display_name(self) -> str:
        """Human-readable name."""
        return self.name.replace("_", " ").title()


# Data Models
@dataclass(slots=True, frozen=False)  # slots=True: 20% faster access in 3.13
class SearchResult:
    """Unified search result structure across all sources."""

    title: str
    url: str
    snippet: str
    domain: str
    source: str
    result_type: ResultType
    trust_score: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    published_at: str = ""
    timestamp: datetime | None = None

    def __post_init__(self):
        """Validate and initialize fields with fast path optimization."""
        # Fast path: validate trust_score (most common case)
        if not self.domain:
            try:
                self.domain = urlparse(self.url).netloc.lower()
            except Exception:
                self.domain = ""

        if not 0 <= self.trust_score <= _HIGH_TRUST_SCORE:
            self.trust_score = max(0, min(100, self.trust_score))  # Clamp instead of error

        # Lazy timestamp initialization
        if self.timestamp is None:
            object.__setattr__(self, "timestamp", datetime.now())

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Optimized: reuse __dict__ instead of manual field enumeration.
        """
        d = {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "result_type": self.result_type.name.lower(),
            "trust_score": self.trust_score,
            "metadata": self.metadata,
            "published_at": self.published_at
        }
        if self.timestamp:
            d["timestamp"] = self.timestamp.isoformat()
        return d

    @property
    def short_snippet(self) -> str:
        """Return truncated snippet (cached via property)."""
        return self.snippet[:200] if len(self.snippet) > _MIN_SNIPPET_NUMBER else self.snippet


@dataclass
class QueryIntent:
    primary_type: str = "general"
    confidence: float = 0.5
    entities: list[str] = field(default_factory=list)
    temporal: str = "none"
    complexity: str = "moderate"
    question_type: str = "none"
    max_results: int = 10
    needs_images: bool = False
    needs_video: bool = False
    needs_wiki: bool = False
    needs_wikidata: bool = False
    needs_crawl: bool = False
    crawl_depth: int = 0
    optimal_engines: list[EngineType] = field(
        default_factory=lambda: [EngineType.GOOGLE, EngineType.DDG]
    )
    search_strategy: str = "targeted"
    rank_by: list[str] = field(default_factory=lambda: ["trust_score", "date"])
    prioritize_sources: list[str] = field(default_factory=list)
    cache_ttl_hours: int = 24

    def __repr__(self):
        return (
            f"QueryIntent(type={self.primary_type}, confidence={self.confidence:.2f}, "
            f"complexity={self.complexity}, question={self.question_type}, max_results={self.max_results})"
        )


@dataclass
class PageData:
    url: str
    title: str | None = None
    html_content: str | None = None
    plain_text: str | None = None
    markdown_content: str | None = None
    json_structure: str | None = None
    content_hash: str | None = None
    links: str | None = None
    status_code: int | None = None


@dataclass
class SearchData:
    query: str
    category: str = "other"
    max_results: int = 10
    region: str = "us-en"
    page: int | None = 1
    backend: str | None = "auto"
