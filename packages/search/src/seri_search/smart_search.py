# Copyright 2025 Timebom (Shvet Saravade)
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
# http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import logging
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from seri_scraper.config import (
    _ENTITY_COUNT_NUMBER,
    _HIGH_WORD_COUNT,
    _MID_WORD_COUNT,
    _QUERY_MINIMUM_LENGTH_LIMIT,
    _SMALL_WORD_COUNT,
    ScraperConfig,
)
from seri_scraper.core import WebScraper
from seri_scraper.error import APIQuotaExceeded, ScraperException

from .duckduckgo import DuckDuckGoOperators, DuckDuckGoSearch
from .Google import GoogleSearch, GoogleSearchOperators
from .wikidata import WikidataSearch
from .wikipedia import WikipediaSearch
from .youtube import YouTubeSearch

logger = logging.getLogger(__name__)

@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    domain: str
    source: str  # google, ddg, wiki, etc.
    trust_score: int  # 0-100
    published_at: str | None = None
    result_type: str = "web"  # web, pdf, video, wiki, paper

    def __post_init__(self):
        if not self.domain:
            try:
                self.domain = urlparse(self.url).netloc.lower()
            except Exception:
                self.domain = ""

# ============================================================================
# NEW: QueryIntent Dataclass
# ============================================================================

@dataclass
class QueryIntent:
    """
    Comprehensive query understanding result.

    This dataclass captures all aspects of query analysis to guide
    intelligent search execution.
    """
    # Core classification
    primary_type: str = "general"  # person, academic, news, tech, visual, video, general
    confidence: float = 0.5  # 0.0-1.0

    # Linguistic analysis
    entities: list[str] = field(default_factory=list)  # Extracted named entities
    temporal: str = "none"  # recent, historical, none
    complexity: str = "moderate"  # simple, moderate, complex
    question_type: str = "none"  # who, what, when, where, why, how, none

    # Resource requirements (dynamic)
    max_results: int = 10
    needs_images: bool = False
    needs_video: bool = False
    needs_wiki: bool = False
    needs_wikidata: bool = False
    needs_crawl: bool = False
    crawl_depth: int = 0  # 0, 1, or 2

    # Engine preferences
    optimal_engines: list[str] = field(default_factory=lambda: ["google", "ddg"])
    search_strategy: str = "targeted"  # targeted, broad, multi-strategy

    # Ranking preferences
    rank_by: list[str] = field(default_factory=lambda: ["trust_score", "date"])
    prioritize_sources: list[str] = field(default_factory=list)

    # Caching strategy
    cache_ttl_hours: int = 24  # Dynamic based on content type

    def __repr__(self):
        return (
            f"QueryIntent(type={self.primary_type}, confidence={self.confidence:.2f}, "
            f"complexity={self.complexity}, question={self.question_type}, "
            f"max_results={self.max_results})"
        )

# === Tier 1: Ultra-Trusted Sources (100/100) ===
TIER_1_DOMAINS = {
    # Academic & Government
    "arxiv.org", "pubmed.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov",
    "nature.com", "sciencedirect.com", "science.org", "pnas.org",
    "doi.org", "biorxiv.org", "medrxiv.org", "researchgate.net",
    "who.int", "cdc.gov", "nih.gov", "fda.gov", "esa.int", "nasa.gov",
    "jstor.org", "ieeexplore.ieee.org", "acm.org", "springer.com",
    "ssrn.com", "repec.org", "nber.org", "cell.com", "thelancet.com",
    # Official & Reference
    "wikipedia.org", "wikidata.org", "wikimedia.org",
    "britannica.com", "loc.gov", "archives.gov",
    "sec.gov", "federalregister.gov", "congress.gov",
    "un.org", "europa.eu", "gov.uk", "whitehouse.gov",
    # Open Access & Repositories
    "plos.org", "mdpi.com", "frontiersin.org", "elifesciences.org",
    "openaccess.org", "doaj.org", "core.ac.uk",
}

# === Tier 2: High Trust (90+) ===
TIER_2_DOMAINS = {
    # Major News Outlets
    "nytimes.com", "washingtonpost.com", "theguardian.com", "bbc.com", "bbc.co.uk",
    "reuters.com", "apnews.com", "npr.org", "wsj.com", "bloomberg.com",
    "economist.com", "ft.com", "usatoday.com", "time.com",
    # Tech & Science Media
    "technologyreview.com", "wired.com", "newscientist.com", "arstechnica.com",
    "sciencedaily.com", "phys.org", "scientificamerican.com", "spectrum.ieee.org",
    # Tech Documentation & Community
    "stackoverflow.com", "github.com", "gitlab.com", "docs.python.org",
    "developer.mozilla.org", "w3.org", "ietf.org", "rfc-editor.org",
}

# === Tier 3: Reliable (80+) ===
TIER_3_DOMAINS = {
    # Educational Institutions (broad TLDs)
    ".edu", ".ac.uk", ".edu.au", ".ac.in",
    # Tech Companies & Platforms
    "google.com", "microsoft.com", "apple.com", "ibm.com", "amazon.com",
    "meta.com", "netflix.com", "nvidia.com", "intel.com", "amd.com",
    # Developer Resources
    "medium.com", "dev.to", "hackernoon.com", "freecodecamp.org",
    "kaggle.com", "towardsdatascience.com", "kdnuggets.com",
    # Reference & Learning
    "coursera.org", "edx.org", "khanacademy.org", "udacity.com",
    "quora.com", "mathoverflow.net", "stackexchange.com",
}

def calculate_trust_score(domain: str, result_type: str = "web") -> int:
    """Calculate trust score based on domain and content type"""
    domain = domain.lower()

    # Tier 1: Ultra-trusted
    if any(t1 in domain for t1 in TIER_1_DOMAINS):
        return 100

    # Tier 2: High trust
    if any(t2 in domain for t2 in TIER_2_DOMAINS):
        return 90

    # Tier 3: Reliable
    if any(t3 in domain for t3 in TIER_3_DOMAINS):
        return 80

    # Boost by content type
    if result_type in ("wiki", "paper"):
        return 85
    if result_type == "pdf":
        return 75
    if result_type == "video":
        return 70

    # Default
    return 60

class SmartSearch:
    """
    The ultimate research orchestrator.
    Routes, dedupes, ranks, enriches, and returns only the best sources.
    """
    def __init__(self, config: ScraperConfig | None = None):
        self.config = config or ScraperConfig()
        self.google = GoogleSearch(self.config)
        self.ddg = DuckDuckGoSearch(self.config)
        self.wiki = WikipediaSearch(self.config)
        self.wikidata = WikidataSearch(self.config)
        self.youtube = YouTubeSearch(config=self.config) if self.config.youtube_api_key else None
        self.web = WebScraper(self.config)

        self._seen_urls = set()
        self._results_buffer: list[SearchResult] = []
        self._youtube_quota_exhausted = False

    # ============================================================================
    # ENHANCEMENT: Advanced Query Analysis & Helpers
    # ============================================================================

    def _analyze_query_advanced(self, query: str) -> QueryIntent:
        """
        Multi-layered query analysis.

        Steps:
        1. Extract entities (people, places, orgs)
        2. Classify question type
        3. Detect temporal indicators
        4. Score complexity
        5. Determine primary type
        6. Calculate resource requirements
        7. Select optimal engines
        8. Set ranking preferences
        """
        intent = QueryIntent()
        q = query.strip()
        q_lower = q.lower()

        # Step 1: Extract entities
        intent.entities = self._extract_entities(q)

        # Step 2: Classify question type
        intent.question_type = self._classify_question(q_lower)

        # Step 3: Detect temporal indicators
        intent.temporal = self._detect_temporal(q_lower)

        # Step 4: Calculate complexity
        intent.complexity = self._calculate_complexity(q, intent)

        # Step 5: Determine primary type
        intent.primary_type = self._determine_primary_type(q_lower, intent)

        # Step 6: Calculate confidence
        intent.confidence = self._calculate_confidence(intent, q_lower)

        # Step 7: Set resource requirements based on type and complexity
        self._set_resource_requirements(intent, q_lower)

        # Step 8: Select optimal engines
        intent.optimal_engines = self._select_optimal_engines(intent)

        # Step 9: Set ranking preferences
        self._set_ranking_preferences(intent)

        # Step 10: Determine cache TTL
        intent.cache_ttl_hours = self._determine_cache_ttl(intent)

        logger.debug(f"Query analysis: {intent}")
        return intent

    def _extract_entities(self, query: str) -> list[str]:
        """Extract named entities using simple pattern matching."""
        entities = []
        # Extract quoted phrases
        quoted = re.findall(r'"([^"]+)"', query)
        entities.extend(quoted)

        # Extract capitalized words (potential proper nouns)
        exclude = {"What", "Who", "When", "Where", "Why", "How", "Is", "Are", "The", "A", "An"}
        words = query.split()
        for word in words:
            clean_word = re.sub(r'[^a-zA-Z0-9]', '', word)
            if (clean_word and clean_word[0].isupper() and
                len(clean_word) > 1 and clean_word not in exclude):
                entities.append(clean_word)

        # Deduplicate
        seen = set()
        unique_entities = []
        for entity in entities:
            if entity not in seen:
                seen.add(entity)
                unique_entities.append(entity)
        return unique_entities

    def _classify_question(self, query: str) -> str:
        """Classify question type based on question words."""
        query = query.strip()
        if query.startswith("who ") or " who " in query:
            return "who"
        if query.startswith("what ") or " what " in query:
            return "what"
        if query.startswith("when ") or " when " in query:
            return "when"
        if query.startswith("where ") or " where " in query:
            return "where"
        if query.startswith("why ") or " why " in query:
            return "why"
        if query.startswith("how ") or " how " in query:
            return "how"

        if query.endswith("?"):
            if any(w in query for w in ["person", "people", "he", "she", "biography"]):
                return "who"
            if any(w in query for w in ["time", "date", "year"]):
                return "when"
            if any(w in query for w in ["place", "location", "city", "country"]):
                return "where"
            return "what"
        return "none"

    def _detect_temporal(self, query: str) -> str:
        """Detect temporal indicators in query."""
        recent = ["latest", "today", "2025", "2024", "current", "new", "breaking", "recent", "now"]
        historical = ["history", "ancient", "past", "was", "were", "historical", "origin", "founded", "born", "died"]

        if any(k in query for k in recent):
            return "recent"
        if any(k in query for k in historical):
            return "historical"
        return "none"

    def _calculate_complexity(self, query: str, intent: QueryIntent) -> str:
        """Calculate query complexity."""
        word_count = len(query.split())
        entity_count = len(intent.entities)
        has_question = intent.question_type != "none"
        has_operators = any(op in query for op in ['"', 'AND', 'OR', 'NOT'])

        if word_count <= _SMALL_WORD_COUNT and entity_count == 0 and not has_question:
            return "simple"
        if (word_count >= _MID_WORD_COUNT or entity_count >= _ENTITY_COUNT_NUMBER or has_operators or (has_question and word_count >= _HIGH_WORD_COUNT)):
            return "complex"
        return "moderate"

    def _determine_primary_type(self, query: str, intent: QueryIntent) -> str:
        """Determine primary query type."""

        # PRIORITY 1: Explicit media type keywords (most specific intent)
        visual_kws = ["image", "photo", "picture", "diagram", "chart", "show me", "look like", "illustration"]
        if any(k in query for k in visual_kws):
            return "visual"

        video_kws = ["video", "watch", "tutorial", "how to", "demo", "gameplay", "clip", "youtube"]
        if any(k in query for k in video_kws):
            return "video"

        # PRIORITY 2: Domain-specific keywords
        academic_kws = ["research", "paper", "study", "scholar", "thesis", "journal", "scientific", "academic"]
        if any(k in query for k in academic_kws):
            return "academic"

        news_kws = ["news", "breaking", "latest", "today", "happened", "report", "update"]
        if any(k in query for k in news_kws):
            return "news"

        tech_kws = ["code", "programming", "python", "javascript", "api", "library", "framework", "tutorial", "github", "error"]
        if any(k in query for k in tech_kws):
            return "tech"

        # PRIORITY 3: Person (entity-based, less specific)
        person_inds = ["who is", "biography", "born", "died", "age", "wife", "husband", "family", "married"]
        if intent.question_type == "who" or any(i in query for i in person_inds):
            return "person"

        return "general"

    def _calculate_confidence(self, intent: QueryIntent, query: str) -> float:
        """Calculate confidence score."""
        confidence = 0.3
        if intent.question_type != "none":
            confidence += 0.2
        confidence += min(0.3, len(intent.entities) * 0.1)
        if intent.primary_type != "general":
            confidence += 0.2
        if intent.temporal != "none":
            confidence += 0.1
        if len(query.split()) >= _QUERY_MINIMUM_LENGTH_LIMIT:
            confidence += 0.1
        return min(1.0, confidence)

    def _set_resource_requirements(self, intent: QueryIntent, query: str):
        """Set resource requirements based on query type and complexity."""
        complexity_results = {"simple": 5, "moderate": 10, "complex": 20}
        intent.max_results = complexity_results.get(intent.complexity, 10)

        type_adjustments = {
            "person": {"max_results": 10, "needs_wiki": True, "needs_wikidata": True},
            "academic": {"max_results": 30, "needs_crawl": True, "crawl_depth": 1},
            "news": {"max_results": 25, "needs_crawl": False},
            "tech": {"max_results": 20, "needs_crawl": True, "crawl_depth": 1},
            "visual": {"max_results": 15, "needs_images": True},
            "video": {"max_results": 12, "needs_video": True},
            "general": {"max_results": 10}
        }

        adjustments = type_adjustments.get(intent.primary_type, {})
        for key, value in adjustments.items():
            setattr(intent, key, value)

        if "how to" in query or "tutorial" in query:
            intent.needs_video = True
        if any(w in query for w in ["what is", "define", "definition", "explain"]):
            intent.needs_wiki = True

    def _select_optimal_engines(self, intent: QueryIntent) -> list[str]:
        """Select optimal search engines."""
        engine_map = {
            "person": ["wiki", "wikidata", "google", "ddg"],
            "academic": ["google", "ddg"],
            "news": ["ddg_news"],
            "tech": ["google", "ddg"],
            "visual": ["ddg_images"],
            "video": ["youtube"],
            "general": ["google", "ddg", "wiki"]
        }
        engines = engine_map.get(intent.primary_type, ["google", "ddg"])

        if intent.needs_images and "ddg_images" not in engines:
            engines.append("ddg_images")
        if intent.needs_video and "youtube" not in engines:
            engines.append("youtube")
        if intent.needs_wiki and "wiki" not in engines:
            engines.append("wiki")
        if intent.needs_wikidata and "wikidata" not in engines:
            engines.append("wikidata")
        return engines

    def _set_ranking_preferences(self, intent: QueryIntent):
        """Set ranking preferences."""
        type_ranking = {
            "person": ["trust_score", "date"],
            "academic": ["trust_score", "date"],
            "news": ["date", "trust_score"],
            "tech": ["trust_score"],
            "visual": ["trust_score"],
            "video": ["date", "trust_score"],
            "general": ["trust_score", "date"]
        }
        intent.rank_by = type_ranking.get(intent.primary_type, ["trust_score", "date"])

        type_sources = {
            "person": ["wikipedia.org", "wikidata.org"],
            "academic": ["arxiv.org", "pubmed.ncbi.nlm.nih.gov", ".edu"],
            "news": ["reuters.com", "apnews.com", "bbc.com"],
            "tech": ["stackoverflow.com", "github.com", "docs.python.org"],
            "video": ["youtube.com"],
            "general": ["wikipedia.org"]
        }
        intent.prioritize_sources = type_sources.get(intent.primary_type, [])

    def _determine_cache_ttl(self, intent: QueryIntent) -> int:
        """Determine cache TTL in hours."""
        ttl_map = {
            "news": 6, "person": 7 * 24, "academic": 14 * 24, "tech": 7 * 24,
            "visual": 30 * 24, "video": 7 * 24, "general": 24
        }
        if intent.temporal == "recent":
            return 6
        return ttl_map.get(intent.primary_type, 24)

    def _collect_from_engine_sync(
        self,
        engine_name: str,
        results: list[dict[str, Any]],
        result_type: str = "web"
    ) -> list[SearchResult]:
        """Synchronous collection from engine results"""
        collected = []
        try:
            for raw in results:
                try:
                    url = raw.get("url") or raw.get("link") or raw.get("href")
                    if not url or url in self._seen_urls:
                        continue

                    self._seen_urls.add(url)

                    # Parse domain safely
                    try:
                        domain = urlparse(url).netloc.lower()
                    except Exception:
                        domain = ""

                    collected.append(SearchResult(
                        title=raw.get("title", "No title"),
                        url=url,
                        snippet=raw.get("snippet", raw.get("description", ""))[:500],
                        domain=domain,
                        source=engine_name,
                        trust_score=calculate_trust_score(domain, result_type),
                        published_at=raw.get("published_at") or raw.get("date") or raw.get("publishedAt"),
                        result_type=result_type,
                    ))
                except Exception as e:
                    logger.debug(f"Failed to parse result from {engine_name}: {e}")
                    continue
        except Exception as e:
            logger.warning(f"{engine_name} collection failed: {e}")

        return collected

    def _search_videos_with_fallback(
        self,
        query: str,
        max_results: int
    ) -> list[SearchResult]:
        """
        Search videos with YouTube API → DDG fallback.

        Tries YouTube first, falls back to DuckDuckGo if:
        - API quota exceeded
        - API call fails
        - No API key configured

        Args:
            query: Search query
            max_results: Maximum results requested

        Returns:
            List of video SearchResult objects
        """
        # Skip YouTube if we know quota is exhausted (cached from previous call)
        if self._youtube_quota_exhausted:
            logger.info("YouTube quota exhausted (cached status), using DDG directly")
            return self._search_ddg_videos(query, max_results)

        # Try YouTube API first
        if self.youtube:
            try:
                yt_response = self.youtube.search(query, max_results=6)
                yt_results = yt_response.get("items", [])

                if yt_results:
                    collected = self._collect_from_engine_sync("youtube", yt_results, "video")
                    logger.info(f"✓ YouTube API: {len(collected)} videos")
                    return collected

            except APIQuotaExceeded as e:
                logger.warning(f"⚠ YouTube quota exceeded: {e}")
                self._youtube_quota_exhausted = True  # Cache quota status
                logger.info("→ Falling back to DuckDuckGo videos...")

            except Exception as e:
                logger.warning(f"YouTube API error: {e}")

        # Fallback to DuckDuckGo
        return self._search_ddg_videos(query, max_results)


    def _search_ddg_videos(self, query: str, max_results: int) -> list[SearchResult]:
        """
        DuckDuckGo video search helper.

        Args:
            query: Search query
            max_results: Maximum results to return

        Returns:
            List of video SearchResult objects
        """
        try:
            ddg_videos = self.ddg.search_videos(query, limit=min(10, max_results))

            if ddg_videos:
                collected = self._collect_from_engine_sync("ddg_videos", ddg_videos, "video")

                if self.youtube:
                    logger.info(f"✓ DDG Videos (fallback): {len(collected)} results")
                else:
                    logger.info(f"✓ DDG Videos: {len(collected)} results (YouTube API key not configured)")

                return collected
            else:
                logger.warning("DDG video search returned no results")
                return []

        except Exception as e:
            logger.error(f"✗ DDG video search failed: {e}")
            return []


    def search(
        self,
        query: str,
        auto_detect: bool = False,
        max_results: int | None = None,
        include_pdfs: bool | None = None,
        include_wiki: bool | None = None,
        include_youtube: bool | None = None,
        deep_crawl: bool | None = None,
    ) -> list[SearchResult]:
        """
        One call → best possible results from all trusted engines.

        Args:
            query: Search query
            auto_detect: Enable intelligent query analysis
            max_results: Max results (auto-detected if None and auto_detect=True)
            include_pdfs: Search for PDF documents
            include_wiki: Include Wikipedia results
            include_youtube: Include YouTube videos
            deep_crawl: Crawl top results for full text

        Returns:
            List of ranked SearchResult objects
        """
        intent: QueryIntent | None = None
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        # AUTO-DETECTION (NEW FEATURE)
        if auto_detect:
            intent = self._analyze_query_advanced(query)
            max_results = max_results or intent.max_results
            include_pdfs = include_pdfs if include_pdfs is not None else (intent.primary_type == "academic")
            include_wiki = include_wiki if include_wiki is not None else intent.needs_wiki
            include_youtube = include_youtube if include_youtube is not None else intent.needs_video
            deep_crawl = deep_crawl if deep_crawl is not None else intent.needs_crawl
            logger.info(f"Auto-detected intent: {intent}")
        else:
            # Defaults for backward compatibility
            max_results = max_results if max_results is not None else 20
            include_pdfs = include_pdfs if include_pdfs is not None else True
            include_wiki = include_wiki if include_wiki is not None else True
            include_youtube = include_youtube if include_youtube is not None else False
            deep_crawl = deep_crawl if deep_crawl is not None else False

        if max_results <= 0:
            raise ValueError("max_results must be a positive integer")

        self._seen_urls.clear()
        self._results_buffer.clear()

        # 1. Wikipedia/Wikidata first – highest precision
        if include_wiki and (not auto_detect or (auto_detect and intent and intent.needs_wiki)):
            try:
                wiki_results = self.wiki.search(query, limit=3)
                collected = self._collect_from_engine_sync("wikipedia", wiki_results, "wiki")
                self._results_buffer.extend(collected)
            except Exception as e:
                logger.warning(f"Wikipedia search failed: {e}")

        # 2. Google + DuckDuckGo
        # Determine which engines to use (default to both if not specified)
        allowed_engines = intent.optimal_engines if auto_detect and intent else ["google", "ddg"]
        # Track results per engine
        engine_results_count = 0
        min_results_threshold = max(5, max_results // 3)  # At least 5 or 1/3 of requested

        # ============================================================================
        # NEW: SMART ENGINE DEDUPLICATION
        # ============================================================================
        if auto_detect and intent:
            # For pure NEWS queries, ddg_news alone is sufficient
            if intent.primary_type == "news" and "ddg_news" in allowed_engines and "ddg" in allowed_engines:
                allowed_engines.remove("ddg")
                logger.debug("Optimized: Using ddg_news exclusively for news query")

            # For pure VIDEO queries, remove unnecessary web engines
            elif intent.primary_type == "video" and "youtube" in allowed_engines:
                # Keep only YouTube for video-only queries
                if "ddg" in allowed_engines:
                    allowed_engines.remove("ddg")
                if "google" in allowed_engines:
                    allowed_engines.remove("google")
                logger.debug("Optimized: Using YouTube exclusively for video query")

            # For pure VISUAL queries, focus on image sources
            elif intent.primary_type == "visual" and "ddg_images" in allowed_engines:
                if "ddg" in allowed_engines:
                    allowed_engines.remove("ddg")
                logger.debug("Optimized: Using ddg_images primarily for visual query")

        if "google" in allowed_engines:
            try:
                google_results = self.google.search(query, limit=max_results)
                collected = self._collect_from_engine_sync("google", google_results, "web")
                self._results_buffer.extend(collected)
                engine_results_count = len(collected)

                # EARLY EXIT: If Google returned enough good results, skip DDG
                if engine_results_count >= min_results_threshold and intent is not None and intent.primary_type in ["academic", "tech", "general"]:
                    logger.info(f"Early exit: Google returned {engine_results_count} results (sufficient)")
                    allowed_engines = [e for e in allowed_engines if e not in ["ddg", "ddg_news"]]

            except (ScraperException, APIQuotaExceeded) as e:
                logger.warning(f"Google search failed: {e}")

        if "ddg" in allowed_engines:
            try:
                # If Google failed or wasn't requested, we might want more results from DDG
                ddg_limit = max_results if "google" not in allowed_engines else max_results
                ddg_results = self.ddg.search(query, limit=ddg_limit)
                collected = self._collect_from_engine_sync("ddg", ddg_results, "web")
                self._results_buffer.extend(collected)
            except (ScraperException, ValueError) as e:
                logger.warning(f"DuckDuckGo search failed: {e}")
        if "ddg_news" in allowed_engines:
            try:
                # If Google failed or wasn't requested, we might want more results from DDG
                ddg_limit = max_results if "google" not in allowed_engines else max_results
                ddg_results = self.ddg.search_news(query, limit=ddg_limit)
                collected = self._collect_from_engine_sync("ddg", ddg_results, "news")
                self._results_buffer.extend(collected)
            except (ScraperException, ValueError) as e:
                logger.warning(f"DuckDuckGo news search failed: {e}")
        if "ddg_images" in allowed_engines:
            try:
                # If Google failed or wasn't requested, we might want more results from DDG
                ddg_limit = max_results if "google" not in allowed_engines else max_results
                ddg_results = self.ddg.search_images(query, limit=ddg_limit)
                collected = self._collect_from_engine_sync("ddg", ddg_results, "images")
                self._results_buffer.extend(collected)
            except (ScraperException, ValueError) as e:
                logger.warning(f"DuckDuckGo images search failed: {e}")
        if "ddg_books" in allowed_engines:
            try:
                # If Google failed or wasn't requested, we might want more results from DDG
                ddg_limit = max_results if "google" not in allowed_engines else max_results
                ddg_results = self.ddg.search_books(query, limit=ddg_limit)
                collected = self._collect_from_engine_sync("ddg", ddg_results, "books")
                self._results_buffer.extend(collected)
            except (ScraperException, ValueError) as e:
                logger.warning(f"DuckDuckGo books search failed: {e}")

        # 3. YouTube (optional)
        # if include_youtube and self.youtube:
        #     try:
        #         yt_response = self.youtube.search(query, max_results=6)
        #         yt_results = yt_response.get("items", [])
        #         collected = self._collect_from_engine_sync("youtube", yt_results, "video")
        #         self._results_buffer.extend(collected)
        #     except Exception as e:
        #         logger.warning(f"YouTube search failed: {e}")

        # 3. YouTube with DuckDuckGo Fallback
        if include_youtube:
            video_results = self._search_videos_with_fallback(query, max_results)
            self._results_buffer.extend(video_results)

        # 4. PDF-specific boost
        if include_pdfs:
            try:
                # Use operators for better PDF search
                pdf_ops = GoogleSearchOperators(query).filetype("pdf")
                pdf_results = self.google.search_with_operators("", operators=pdf_ops, limit=8)
                collected = self._collect_from_engine_sync("google_pdf", pdf_results, "pdf")
                self._results_buffer.extend(collected)
            except Exception as e:
                logger.warning(f"PDF search failed: {e}")

        # Rank: Trust Score → Date → Relevance
        ranked = sorted(
            self._results_buffer,
            key=lambda r: (-r.trust_score, r.published_at or "", r.title.lower()),
        )
        final = ranked[:max_results]

        # Optional: Deep crawl top 3–5 for full text
        if deep_crawl:
            self._deep_crawl_top_results_sync(final[:5])

        logger.info(f"SmartSearch returned {len(final)} results from {len(self._results_buffer)} total")
        return final

    def search_academic(
        self,
        query: str,
        max_results: int = 20,
        include_preprints: bool = True,
    ) -> list[SearchResult]:
        """
        Academic-focused search with operators.
        Prioritizes papers, preprints, and scholarly articles.
        """
        self._seen_urls.clear()
        self._results_buffer.clear()

        # Build academic-focused queries
        academic_sites = ["arxiv.org", "pubmed.ncbi.nlm.nih.gov", "scholar.google.com"]

        for site in academic_sites:
            try:
                ops = GoogleSearchOperators(query).site(site)
                results = self.google.search_with_operators("", operators=ops, limit=10)
                collected = self._collect_from_engine_sync(f"academic_{site}", results, "paper")
                self._results_buffer.extend(collected)
            except Exception as e:
                logger.debug(f"Academic search on {site} failed: {e}")

        # Add PDF search
        try:
            pdf_ops = GoogleSearchOperators(query).filetype("pdf")
            pdf_results = self.google.search_with_operators("", operators=pdf_ops, limit=10)
            collected = self._collect_from_engine_sync("academic_pdf", pdf_results, "pdf")
            self._results_buffer.extend(collected)
        except Exception as e:
            logger.debug(f"PDF search failed: {e}")

        # Rank by trust score (academic sources will score 100)
        ranked = sorted(
            self._results_buffer,
            key=lambda r: (-r.trust_score, r.published_at or "", r.title.lower()),
        )
        return ranked[:max_results]

    def search_news(
        self,
        query: str,
        max_results: int = 20,
        recent_days: int | None = 30,
    ) -> list[SearchResult]:
        """
        News-focused search with recency filter.
        """
        self._seen_urls.clear()
        self._results_buffer.clear()

        # Try DuckDuckGo news
        try:
            news_results = self.ddg.search_news(query, limit=max_results)
            collected = self._collect_from_engine_sync("ddg_news", news_results, "web")
            self._results_buffer.extend(collected)
        except Exception as e:
            logger.warning(f"DDG news search failed: {e}")

        # Add Google news with date filter
        if recent_days:
            from datetime import datetime, timedelta
            date_after = (datetime.now() - timedelta(days=recent_days)).strftime("%Y-%m-%d")
            try:
                ops = GoogleSearchOperators(query).after(date_after)
                results = self.google.search_with_operators("", operators=ops, limit=max_results)
                collected = self._collect_from_engine_sync("google_news", results, "web")
                self._results_buffer.extend(collected)
            except Exception as e:
                logger.warning(f"Google news search failed: {e}")

        # Rank by date (most recent first)
        ranked = sorted(
            self._results_buffer,
            key=lambda r: (r.published_at or "", -r.trust_score),
            reverse=True
        )
        return ranked[:max_results]

    def search_tech(
        self,
        query: str,
        max_results: int = 20,
        include_github: bool = True,
    ) -> list[SearchResult]:
        """
        Tech/developer-focused search.
        Prioritizes documentation, Stack Overflow, GitHub.
        """
        self._seen_urls.clear()
        self._results_buffer.clear()

        tech_sites = ["stackoverflow.com", "developer.mozilla.org", "docs.python.org"]
        if include_github:
            tech_sites.append("github.com")

        for site in tech_sites:
            try:
                ops = GoogleSearchOperators(query).site(site)
                results = self.google.search_with_operators("", operators=ops, limit=8)
                collected = self._collect_from_engine_sync(f"tech_{site}", results, "web")
                self._results_buffer.extend(collected)
            except Exception as e:
                logger.debug(f"Tech search on {site} failed: {e}")

        # Also use DuckDuckGo's quick tech search
        try:
            tech_query = DuckDuckGoOperators.quick_tech_search(query)
            results = self.ddg.search(tech_query, limit=max_results)
            collected = self._collect_from_engine_sync("ddg_tech", results, "web")
            self._results_buffer.extend(collected)
        except Exception as e:
            logger.debug(f"DDG tech search failed: {e}")

        ranked = sorted(
            self._results_buffer,
            key=lambda r: (-r.trust_score, r.title.lower()),
        )
        return ranked[:max_results]

    def _deep_crawl_top_results_sync(self, results: list[SearchResult]):
        """Fetch full text for top results (synchronous)"""
        for r in results:
            if r.result_type in ("web", "pdf", "wiki"):
                try:
                    # Consume generator
                    crawl_generator = self.web.scrape(r.url, max_depth=0, max_pages=1)
                    for _ in crawl_generator:
                        break
                except Exception as e:
                    logger.debug(f"Failed to crawl {r.url}: {e}")

    def get_full_texts(self, results: list[SearchResult]) -> dict[str, str]:
        """Return {url: plain_text} for already-crawled pages"""
        texts = {}
        for r in results:
            try:
                cached = self.web.get_cached_page(r.url)
                if cached and cached.get("plain_text"):
                    texts[r.url] = cached["plain_text"][:100_000]
            except Exception as e:
                logger.debug(f"Failed to get cached page for {r.url}: {e}")
        return texts

    def build_rag_context(self, results: list[SearchResult], max_chars: int = 80_000) -> str:
        """
        Build citation-rich context for LLM.

        Args:
            results: List of SearchResult objects
            max_chars: Maximum characters in context

        Returns:
            Formatted context string with citations
        """
        context = []
        full_texts = self.get_full_texts(results)

        for i, r in enumerate(results[:12], 1):
            try:
                text = full_texts.get(r.url, r.snippet)
                if text:
                    context.append(
                        f"[{i}] {r.title}\n"
                        f"Source: {r.url} | Trust: {r.trust_score}/100 | Type: {r.result_type}\n"
                        f"{text.strip()}\n"
                    )
            except Exception as e:
                logger.debug(f"Failed to build context for result {i}: {e}")

        final = "\n".join(context)
        if len(final) > max_chars:
            return final[:max_chars] + "\n\n... (truncated for length)"
        return final

    def search_multimodal(
        self,
        query: str,
        max_results: int = 20,
    ) -> dict[str, list[SearchResult]]:
        """
        Search across all modalities and return categorized results.

        Args:
            query: Search query
            max_results: Target number of results PER CATEGORY (approximate)

        Returns:
            Dict with keys: web, pdf, video, wiki, images, paper
        """
        results = {
            "web": [],
            "pdf": [],
            "video": [],
            "wiki": [],
            "images": [],
            "paper": [], # Added missing key for academic papers
        }

        # 1. Text/Video Search
        # We ask for 3x max_results to ensure we get enough variety
        # before the main 'search' method truncates the list.
        try:
            search_results = self.search(
                query,
                auto_detect=True, # We force specific flags for multimodal
                max_results=max_results * 2,
                include_pdfs=None,
                include_wiki=None,
                include_youtube=None,
                deep_crawl=False,
            )

            # Distribute results into buckets
            for r in search_results:
                if r.result_type in results:
                    results[r.result_type].append(r)
                else:
                    results["web"].append(r) # Fallback

        except Exception as e:
            logger.error(f"Multimodal text search failed: {e}")

        # 2. Image Search (Separate source)
        try:
            # Fetch specifically for images
            img_results = self.ddg.search_images(query, limit=max_results)
            for img in img_results:
                try:
                    domain = urlparse(img.get("url", "")).netloc.lower()
                    results["images"].append(SearchResult(
                        title=img.get("title", ""),
                        url=img.get("url", ""),
                        snippet=img.get("source", "")[:500],
                        domain=domain,
                        source="ddg_images",
                        trust_score=calculate_trust_score(domain, "web"),
                        result_type="image",
                    ))
                except Exception as e:
                    logger.debug(f"Failed to parse image result: {e}")
        except Exception as e:
            logger.warning(f"Image search failed: {e}")

        # 3. Final Trim
        # Ensure we don't return 60 results if the user asked for 20-ish context
        # We trim each category to keep the response balanced.
        for key in results:
            limit = max_results
            if key == "wiki":
                limit = 3   # Don't need 20 wikis
            if key == "video":
                limit = 5  # Don't need 20 videos
            results[key] = results[key][:limit]

        logger.info(
            f"Multimodal search: {len(results['web'])} web, {len(results['video'])} video, "
            f"{len(results['images'])} images"
        )
        return results
