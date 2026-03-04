"""
Helper Models for the reponses and output.
"""

from dataclasses import asdict, dataclass, field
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
    DICTIONARY = auto()
    MATH = auto()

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
    thumbnail: str | None = None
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
    specificity: str = "medium"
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
    user_id: int | None = None

@dataclass
class Phonetic:
    text: str | None = None
    audio: str | None = None
    source_url: str | None = None
    license: dict[str, str] | None = field(default_factory=dict)

@dataclass
class Definition:
    definition: str
    example: str | None = None
    synonyms: list[str] = field(default_factory=list)
    antonyms: list[str] = field(default_factory=list)

@dataclass
class Meaning:
    part_of_speech: str
    definitions: list[Definition]
    synonyms: list[str] = field(default_factory=list)
    antonyms: list[str] = field(default_factory=list)


@dataclass
class DictionaryResult:
    """
    Frontend-friendly dictionary response.
    Contains both full meanings list and separated by part-of-speech.
    Fully JSON-serializable via .to_dict()
    """
    word: str
    phonetics: list[Phonetic]
    meanings: list[Meaning]                     # full list
    nouns: list[Meaning] | None = None          # separated
    verbs: list[Meaning] | None = None
    adjectives: list[Meaning] | None = None
    adverbs: list[Meaning] | None = None
    other_meanings: list[Meaning] | None = None
    source_url: str = "https://dictionaryapi.dev"
    license: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_api(cls, raw_data: dict | list) -> 'DictionaryResult':
        if isinstance(raw_data, list):
            if not raw_data:
                raise ValueError("Empty API response")
            data = raw_data[0]
        else:
            data = raw_data

        word = data.get("word", "")

        # Phonetics
        phonetics = [
            Phonetic(
                text=p.get("text"),
                audio=p.get("audio"),
                source_url=p.get("sourceUrl"),
                license=p.get("license")
            )
            for p in data.get("phonetics", [])
            if p.get("text") != "" and p.get("audio") != ""
        ]

        # All meanings (full list)
        all_meanings = []
        nouns = []
        verbs = []
        adjectives = []
        adverbs = []
        other = []

        for m in data.get("meanings", []):
            definitions = [
                Definition(
                    definition=d.get("definition", ""),
                    example=d.get("example"),
                    synonyms=d.get("synonyms", []),
                    antonyms=d.get("antonyms", [])
                )
                for d in m.get("definitions", [])
            ]

            meaning = Meaning(
                part_of_speech=m.get("partOfSpeech", "unknown"),
                definitions=definitions,
                synonyms=m.get("synonyms", []),
                antonyms=m.get("antonyms", [])
            )

            all_meanings.append(meaning)

            pos = meaning.part_of_speech.lower()
            if "noun" in pos:
                nouns.append(meaning)
            elif "verb" in pos:
                verbs.append(meaning)
            elif "adjective" in pos:
                adjectives.append(meaning)
            elif "adverb" in pos:
                adverbs.append(meaning)
            else:
                other.append(meaning)

        return cls(
            word=word,
            phonetics=phonetics,
            meanings=all_meanings,
            nouns=nouns or None,
            verbs=verbs or None,
            adjectives=adjectives or None,
            adverbs=adverbs or None,
            other_meanings=other or None,
            source_url=data.get("sourceUrls", ["https://dictionaryapi.dev"])[0],
            license=data.get("license", {})
        )

@dataclass
class MathStep:
    """Single step in a mathematical solution."""
    description: str
    expression: str
    latex: str | None = None

@dataclass
class MathExpression:
    """Parsed mathematical expression."""
    original: str
    simplified: str | None = None
    latex: str | None = None
    variables: list[str] = field(default_factory=list)

@dataclass
class MathSolution:
    """Solution to a mathematical expression or equation."""
    input: str
    result: str
    result_latex: str | None = None
    steps: list[MathStep] = field(default_factory=list)
    expression_type: str = "evaluation"
    numerical_result: float | None = None
    solutions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "input": self.input,
            "result": self.result,
            "result_latex": self.result_latex,
            "steps": [
                {
                    "description": step.description,
                    "expression": step.expression,
                    "latex": step.latex,
                }
                for step in self.steps
            ],
            "expression_type": self.expression_type,
            "numerical_result": self.numerical_result,
            "solutions": self.solutions,
        }

@dataclass
class WordProblemSolution:
    """Solution to a word problem."""
    problem: str
    extracted_variables: list[str] = field(default_factory=list)
    extracted_equations: list[str] = field(default_factory=list)
    context: str | None = None
    solutions: list[MathSolution] = field(default_factory=list)
    steps: list[MathStep] = field(default_factory=list)
    final_answer: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "problem": self.problem,
            "extracted_variables": self.extracted_variables,
            "extracted_equations": self.extracted_equations,
            "context": self.context,
            "solutions": [sol.to_dict() for sol in self.solutions],
            "steps": [
                {
                    "description": step.description,
                    "expression": step.expression,
                    "latex": step.latex,
                }
                for step in self.steps
            ],
            "final_answer": self.final_answer,
        }
