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
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from seri_scraper.core import WebScraper
from seri_tools import DictionarySearch, MathSolver
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _ENTITY_COUNT_NUMBER,
    _HIGH_WORD_COUNT,
    _QUERY_MINIMUM_LENGTH_LIMIT,
    _SMALL_WORD_COUNT,
    TIER_1_DOMAINS,
    TIER_2_DOMAINS,
    TIER_3_DOMAINS,
)
from seri_utils.error import APIQuotaExceeded, RobotsTxtBlocked
from seri_utils.models import (
    EngineType,
    QueryIntent,
    ResultType,
    SearchData,
    SearchResult,
)
from seri_utils.utils import normalize_url

from .duckduckgo import DuckDuckGoOperators, DuckDuckGoSearch
from .fastrank import FastRanker
from .google import GoogleSearch, GoogleSearchOperators
from .wikidata import WikidataSearch
from .wikipedia import WikipediaSearch
from .youtube import YouTubeSearch

# Pre-compiled patterns (Global scope for speed)
# QUESTION_PATTERNS = {
#     'who': re.compile(r'\b(who|who is|who was|who are|biography|profile|founder|ceo|author)\b', re.IGNORECASE),
#     'what': re.compile(r'\b(what|what is|what are|what does|define|meaning|definition)\b', re.IGNORECASE),
#     'where': re.compile(r'\b(where|where is|where was|location|located|address|coordinates)\b', re.IGNORECASE),
#     'when': re.compile(r'\b(when|when was|when did|date|year|timeline)\b', re.IGNORECASE),
#     'why': re.compile(r'\b(why|why does|reason|cause|purpose)\b', re.IGNORECASE),
#     'how': re.compile(r'\b(how|how to|how does|how is|tutorial|guide|steps)\b', re.IGNORECASE),
# }

# PROPER_NOUN_PATTERN = re.compile(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b')
CURRENT_YEAR = datetime.now().year
RECENT_YEARS = {str(CURRENT_YEAR), str(CURRENT_YEAR + 1), str(CURRENT_YEAR - 1)}

logger = logging.getLogger(__name__)


def calculate_trust_score(domain: str, result_type: ResultType = ResultType.WEB) -> int:
    domain = domain.lower()
    if any(t1 in domain for t1 in TIER_1_DOMAINS):
        return 100
    if any(t2 in domain for t2 in TIER_2_DOMAINS):
        return 90
    if any(t3 in domain for t3 in TIER_3_DOMAINS):
        return 80
    if result_type in (ResultType.WIKI, ResultType.ACADEMIC):
        return 85
    if result_type == ResultType.NEWS:
        return 75
    if result_type == ResultType.VIDEOS:
        return 70
    return 60


class SmartSearch:
    def __init__(self, config: SettingsConfig | None = None):
        self.config = config or SettingsConfig()
        self.google = GoogleSearch(self.config)
        self.ddg = DuckDuckGoSearch(self.config)
        self.dictionary = DictionarySearch(self.config)
        self.math_solver = MathSolver()
        self.wiki = WikipediaSearch(self.config)
        self.wikidata = WikidataSearch(self.config)
        self.youtube = YouTubeSearch(config=self.config) if self.config.youtube_api_key else None
        self.web = WebScraper(self.config)
        self._seen_urls = set()
        self._results_buffer: list[SearchResult] = []
        self._youtube_quota_exhausted = False

    def _classify_query_type(self, query: str) -> str:
        """
        Returns:
            "dictionary", "math", "word_problem", "search", "mixed"
        """
        q = query.lower().strip()

        # Dictionary signals (strong)
        if (
            len(q.split()) <= 3
            and (
                "define" in q
                or "meaning of" in q
                or "what is" in q
                or "what does" in q
                or q.startswith(("who is ", "what is ", "define "))
                or "pronunciation" in q
                or "spell" in q
            )
        ):
            # Very likely single-word or short-phrase definition
            words = q.split()
            if len(words) == 1 or (len(words) == 2 and words[0] in {"define", "meaning"}):
                return "dictionary"

        # Math / calculation signals
        math_indicators = {
            "calculate", "solve", "find", "how much", "how many", "what is",
            "equals", "sum", "difference", "product", "quotient", "times",
            "divided by", "plus", "minus", "integral", "derivative", "∫", "d/d"
        }
        has_math_word = any(word in q for word in math_indicators)
        has_numbers = bool(re.search(r'\d', q))
        has_operators = bool(re.search(r'[+\-*/=]', q))

        if has_numbers and (has_math_word or has_operators):
            if "=" in q or "find" in q or "solve" in q or "what" in q:
                return "word_problem" if len(q.split()) > 6 else "math"
            return "math"

        # Default to normal search
        return "search"

    def _analyze_query_advanced(self, query: str) -> QueryIntent:
        intent, q = QueryIntent(), query.strip()

        # Entity extraction
        words = q.split()
        intent.entities = [w for w in words if w[0].isupper() and len(w) > 2][:_ENTITY_COUNT_NUMBER]

        # Question type
        q_lower = q.lower()
        for qtype in ["who", "what", "when", "where", "why", "how"]:
            if q_lower.startswith(qtype):
                intent.question_type = qtype
                break

        # Temporal detection
        temporal_keywords = {
            "recent",
            "latest",
            "today",
            "yesterday",
            "news",
            "current",
            "now",
        }
        if any(kw in q_lower for kw in (RECENT_YEARS | temporal_keywords)):
            intent.temporal = "recent"
        elif any(kw in q_lower for kw in ["history", "historical", "past", "ancient"]):
            intent.temporal = "historical"

        # Complexity scoring
        word_count = len(words)
        intent.complexity = (
            "complex"
            if word_count > _HIGH_WORD_COUNT
            else "simple"
            if word_count < _SMALL_WORD_COUNT
            else "moderate"
        )

        # Primary type classification
        academic_kw = {"paper", "study", "research", "journal", "doi", "arxiv", "pubmed"}
        person_kw = {"who is", "biography", "profile"}
        news_kw = {"news", "breaking", "latest", "update"}
        tech_kw = {"code", "programming", "api", "documentation", "tutorial", "github"}
        video_kw = {"video", "youtube", "watch", "tutorial"}
        image_kw = {"image", "images", "photo", "photos", "picture", "pictures"}

        if any(kw in q_lower for kw in academic_kw):
            intent.primary_type, intent.confidence = "academic", 0.8
        elif any(kw in q_lower for kw in person_kw):
            intent.primary_type, intent.confidence = "person", 0.75
        elif any(kw in q_lower for kw in news_kw):
            intent.primary_type, intent.confidence = "news", 0.8
        elif any(kw in q_lower for kw in tech_kw):
            intent.primary_type, intent.confidence = "tech", 0.75
        elif any(kw in q_lower for kw in video_kw):
            intent.primary_type, intent.confidence = "video", 0.8
        elif any(kw in q_lower for kw in image_kw):
            intent.primary_type, intent.confidence = "image", 0.8

        # Resource requirements
        intent.max_results = (
            30 if intent.complexity == "complex" else 15 if intent.complexity == "moderate" else 10
        )
        intent.needs_wiki = intent.primary_type in (
            "person",
            "general",
        ) or intent.question_type in ("who", "what")
        intent.needs_video = intent.primary_type == "video" or "video" in q_lower
        intent.needs_images = intent.primary_type == "image" or any(
            kw in q_lower for kw in image_kw
        )
        intent.needs_crawl = intent.complexity == "complex"
        intent.crawl_depth = (
            2 if intent.complexity == "complex" else 1 if intent.complexity == "moderate" else 0
        )

        # Engine preferences
        if intent.primary_type == "academic":
            intent.optimal_engines = [EngineType.GOOGLE, EngineType.DDG]
            intent.prioritize_sources = ["arxiv.org", "scholar.google.com", "pubmed"]
        elif intent.primary_type == "news":
            intent.optimal_engines = [EngineType.DDG, EngineType.GOOGLE]
            intent.rank_by = ["date", "trust_score"]
        elif intent.primary_type == "tech":
            intent.optimal_engines = [EngineType.GOOGLE, EngineType.DDG]
            intent.prioritize_sources = ["stackoverflow.com", "github.com"]

        # Cache strategy
        intent.cache_ttl_hours = (
            1 if intent.temporal == "recent" else 168 if intent.temporal == "historical" else 24
        )

        return intent
    # def _analyze_query_advanced(self, query: str) -> QueryIntent:
    #     intent = QueryIntent()
    #     q_raw = query.strip()
    #     if not q_raw:
    #         return intent

    #     # Fast path: minimal normalization only when necessary
    #     if q_raw.islower() or q_raw.isupper():
    #         words_raw = q_raw.split()
    #         q_norm = " ".join(w.capitalize() if w.lower() not in STOP_WORDS else w for w in words_raw)
    #     else:
    #         q_norm = q_raw

    #     q_lower = q_norm.lower()
    #     words = q_norm.split()
    #     word_set = set(words)  # one-time set creation for fast lookups

    #     # 1. Question Type
    #     for qtype, pattern in QUESTION_PATTERNS.items():
    #         if pattern.search(q_norm):
    #             intent.question_type = qtype
    #             if q_lower.startswith(qtype):
    #                 intent.confidence += 0.2
    #             break

    #     # 2. Entity Extraction
    #     candidates = PROPER_NOUN_PATTERN.findall(q_norm)
    #     filtered_entities = [
    #         ent for ent in candidates
    #         if ent.lower() not in STOP_WORDS and ent.lower() not in {'who', 'what', 'where', 'when', 'why', 'how'}
    #     ]

    #     if not filtered_entities and len(words) > 1:
    #         meaningful = [w for w in words[1:] if len(w) > 2 and w.lower() not in STOP_WORDS]
    #         if meaningful:
    #             filtered_entities = [meaningful[-1]]

    #     intent.entities = filtered_entities[:_ENTITY_COUNT_NUMBER]

    #     # 3. Type & Engine Routing
    #     if intent.question_type == 'who':
    #         intent.primary_type = 'person'
    #         intent.optimal_engines = [EngineType.WIKIPEDIA, EngineType.GOOGLE]
    #         intent.max_results = 8
    #         intent.needs_wiki = True
    #     elif intent.question_type == 'where':
    #         intent.primary_type = 'location'
    #         intent.optimal_engines = [EngineType.GOOGLE, EngineType.DDG]
    #         intent.rank_by = ['trust_score']
    #     elif (not intent.question_type or intent.question_type == 'what') and intent.entities:
    #         intent.primary_type = 'entity'
    #         intent.needs_wiki = True
    #         intent.max_results = 12

    #     # 4. Temporal (fast set intersection)
    #     if word_set & (RECENT_YEARS | {"latest", "recent", "current", "now", "today", "news"}):
    #         intent.temporal = "recent"
    #     elif word_set & {"history", "historical", "past", "ancient", "origin", "born", "died"}:
    #         intent.temporal = "historical"

    #     # 5. Specificity & Complexity
    #     word_count = len(words)
    #     entity_count = len(intent.entities)
    #     has_question = bool(intent.question_type)

    #     if entity_count >= 2 or (word_count <= 7 and has_question):
    #         intent.specificity = "high"
    #     elif entity_count >= 1 or (word_count <= 12 and has_question):
    #         intent.specificity = "medium"
    #     else:
    #         intent.specificity = "low"

    #     if word_count > _HIGH_WORD_COUNT or entity_count >= 3:
    #         intent.complexity = "complex"
    #     elif word_count < _SMALL_WORD_COUNT or intent.specificity == "high":
    #         intent.complexity = "simple"
    #     else:
    #         intent.complexity = "moderate"

    #     # 6. Resource Strategy
    #     if intent.specificity == "high" or has_question:
    #         intent.max_results = 12
    #         intent.crawl_depth = 0
    #         intent.needs_wiki = True
    #     else:
    #         intent.max_results = 25
    #         intent.needs_crawl = True

    #     # 7. Confidence
    #     conf = 0.30
    #     if has_question: conf += 0.25
    #     if entity_count > 0:conf += 0.20
    #     if intent.specificity == "high": conf += 0.15
    #     if intent.temporal: conf += 0.10
    #     intent.confidence = min(1.0, conf)

    #     return intent

    def _collect_from_engine_sync(
        self, source: str, results: list[dict[str, Any]], result_type: ResultType
    ) -> list[SearchResult]:
        collected = []
        for r in results:
            url = r.get("url", "")
            if not url or url in self._seen_urls:
                continue
            self._seen_urls.add(url)

            try:
                domain = urlparse(url).netloc.lower()
                # snippet = r.get("snippet", r.get("description", r.get("source", "")))
                collected.append(
                    SearchResult(
                        title=r.get("title", "")[:200],
                        url=url,
                        snippet=r.get("snippet", r.get("description", r.get("source", "")))[:500],
                        domain=domain,
                        source=source,
                        trust_score=calculate_trust_score(domain, result_type),
                        metadata={"published_at": r.get("published_at")},
                        result_type=result_type,
                    )
                )
            except Exception as e:
                logger.debug(f"Failed to collect result from {source}: {e}")
        return collected

    def _rank_results(self, rank_by: list[str] | None = None) -> list[SearchResult]:
        rank_by = rank_by or ["trust_score", "date"]

        def sort_key(r: SearchResult):
            keys = []
            for criterion in rank_by:
                if criterion == "trust_score":
                    keys.append(-r.trust_score)
                elif criterion == "date":
                    keys.append(r.metadata.get("published_at", "") or "")
                elif criterion == "title":
                    keys.append(r.title.lower())
            return tuple(keys)

        return sorted(self._results_buffer, key=sort_key, reverse=("date" in rank_by))

    async def get_page_content(
        self,
        url: str,
        max_depth: int = 0,              # default: just the page itself
        max_pages: int = 1,
        prefer_markdown: bool = True,
        timeout_sec: int = 18,
    ) -> dict[str, Any] | None:
        """
        On-demand fetch & parse of a single page (or very shallow crawl).
        Intended to be called when user explicitly requests full content of a result.

        Returns dict with at least:
        {
            "url": str,
            "final_url": str,
            "title": str | None,
            "plain_text": str | None,
            "markdown": str | None,
            "status": "success" | "timeout" | "error" | "blocked" | "not_found",
            "error_message": str | None,
            "from_cache": bool
        }
        """
        normalized_url = normalize_url(url)

        # 1. Fast path: check cache first
        cached = self.web.get_cached_page(normalized_url)
        if cached and cached.get("plain_text"):
            return {
                "url": url,
                "final_url": cached.get("url", url),
                "title": cached.get("title"),
                "plain_text": cached.get("plain_text"),
                "markdown": cached.get("markdown_content"),
                "status": "success",
                "from_cache": True
            }

        # 2. Not in cache → perform light scrape
        try:
            scraper = WebScraper(self.config)
            # Override timeout if needed (very important for UX)
            scraper.config.timeout = min(scraper.config.timeout, timeout_sec)

            scraped_urls = []

            # We consume only one iteration — safe even if depth > 0
            scraped_urls = await self.web.scrape(           # ← add await
                start_url=normalize_url(url),
                max_depth=max_depth,
                max_pages=max_pages,
                skip_unchanged=True
            )

            if not scraped_urls:
                return {
                    "url": url,
                    "status": "no_content",
                    "error_message": "Page could not be fetched or parsed",
                    "from_cache": False
                }

            # Get the freshly stored content
            fresh = self.web.get_cached_page(normalized_url)
            if not fresh or not fresh.get("plain_text"):
                return {
                    "url": url,
                    "status": "parse_failed",
                    "error_message": "Content was fetched but could not be extracted",
                    "from_cache": False
                }

            content_key = "markdown_content" if prefer_markdown else "plain_text"
            main_content = fresh.get(content_key) or fresh.get("plain_text", "")

            return {
                "url": url,
                "final_url": fresh.get("url", url),
                "title": fresh.get("title"),
                "plain_text": fresh.get("plain_text"),
                "markdown": fresh.get("markdown_content"),
                "selected_content": main_content[:220_000],  # hard cap
                "status": "success",
                "from_cache": False,
                "fetched_at": fresh.get("timestamp", None)
            }

        except RobotsTxtBlocked:
            return {
                "url": url,
                "status": "blocked",
                "error_message": "Blocked by robots.txt",
                "from_cache": False
            }
        except Exception as e:
            logger.warning(f"Light scrape failed for {url}: {e}", exc_info=False)
            return {
                "url": url,
                "status": "error",
                "error_message": str(e)[:180],
                "from_cache": False
            }

    async def get_page_content_lazy(
        self,
        url: str,
    ) -> dict[str, Any] | None:
        """Even stricter version: only the exact page, aggressive timeout."""
        return await self.get_page_content(
            url=url,
            max_depth=0,
            max_pages=1,
            timeout_sec=14,
            prefer_markdown=True,
        )

    def web_search(
        self,
        query: str,
        max_results: int = 20,
        engine: EngineType = EngineType.AUTO,
        include_wiki: bool = True,
        user_id: int | None = None
    ) -> list[SearchResult]:
        """
        Pure web search using a single engine (Google OR DuckDuckGo).

        Args:
            query: Search query
            max_results: Maximum number of results to return
            engine: Search engine to use - "google", "ddg", or "auto" (selects based on availability)
            include_wiki: Whether to include Wikipedia results

        Returns:
            List of SearchResult objects
        """
        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            raise ValueError(
                f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required."
            )

        self._seen_urls.clear()
        self._results_buffer.clear()

        # Wikipedia search if requested
        if include_wiki:
            try:
                wiki_results = self.wiki.search(SearchData(query, max_results=3, user_id=user_id))
                self._results_buffer.extend(
                    self._collect_from_engine_sync("wikipedia", wiki_results, ResultType.WIKI)
                )
            except Exception as e:
                logger.warning(f"Wikipedia search failed: {e}")

        # Determine which engine to use
        selected_engine = engine
        if engine == "auto":
            # Try Google first, fallback to DuckDuckGo if unavailable
            selected_engine = EngineType.GOOGLE if self.google else EngineType.DDG

        # Perform search with selected engine
        if selected_engine == EngineType.GOOGLE:
            try:
                google_results = self.google.search(SearchData(query, max_results=max_results, user_id=user_id))
                self._results_buffer.extend(
                    self._collect_from_engine_sync("google", google_results, ResultType.WEB)
                )
                logger.info(f"Web search using Google: {len(self._results_buffer)} results")
            except APIQuotaExceeded:
                logger.warning("Google API quota exceeded, falling back to DuckDuckGo")
                selected_engine = EngineType.DDG
            except Exception as e:
                logger.error(f"Google search failed: {e}, falling back to DuckDuckGo")
                selected_engine = EngineType.DDG

        if selected_engine == EngineType.DDG:
            try:
                ddg_results = self.ddg.search(SearchData(query, max_results=max_results, user_id=user_id))
                self._results_buffer.extend(
                    self._collect_from_engine_sync("ddg", ddg_results, ResultType.WEB)
                )
                logger.info(f"Web search using DuckDuckGo: {len(self._results_buffer)} results")
            except Exception as e:
                logger.error(f"DuckDuckGo search failed: {e}")

        # Rank and return
        ranked = self._rank_results(["trust_score", "date"])
        return ranked[:max_results]

    def image_search(
        self,
        query: str,
        max_results: int = 20,
        user_id: int | None = None
    ) -> list[SearchResult]:
        """
        Image-specific search using DuckDuckGo image search.

        Args:
            query: Search query
            max_results: Maximum number of images to return

        Returns:
            List of SearchResult objects with result_type="image"
        """
        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            raise ValueError(
                f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required."
            )

        self._seen_urls.clear()
        self._results_buffer.clear()

        try:
            img_results = self.ddg.search_images(SearchData(query, max_results=max_results, user_id=user_id))
            for img in img_results:
                url = img.get("url", "")
                if not url or url in self._seen_urls:
                    continue
                self._seen_urls.add(url)

                try:
                    domain = urlparse(url).netloc.lower()
                    self._results_buffer.append(
                        SearchResult(
                            title=img.get("title", "")[:200],
                            url=url,
                            snippet=img.get("source", "")[:500],
                            domain=domain,
                            source="ddg_images",
                            trust_score=calculate_trust_score(domain, ResultType.IMAGES),
                            result_type=ResultType.IMAGES,
                        )
                    )
                except Exception as e:
                    logger.debug(f"Failed to parse image result: {e}")
            # self._results_buffer.extend(self._collect_from_engine_sync(source="ddg_images", results=img_results, result_type=ResultType.IMAGES))

            logger.info(f"Image search: {len(self._results_buffer)} results")
        except Exception as e:
            logger.error(f"Image search failed: {e}")

        return self._results_buffer[:max_results]

    def video_search(
        self,
        query: str,
        max_results: int = 20,
        user_id: int | None = None
    ) -> list[SearchResult]:
        """
        Video-specific search using YouTube API.

        Args:
            query: Search query
            max_results: Maximum number of videos to return

        Returns:
            List of SearchResult objects with result_type="video"
        """
        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            raise ValueError(
                f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required."
            )

        self._seen_urls.clear()
        self._results_buffer.clear()

        if not self.youtube:
            logger.warning("YouTube API key not configured, video search unavailable")
            return []

        if self._youtube_quota_exhausted:
            logger.warning("YouTube quota exhausted for this session")
            return []

        try:
            yt_results = self.youtube.search(SearchData(query=query, max_results=max_results, user_id=user_id))
            self._results_buffer.extend(
                self._collect_from_engine_sync("youtube", yt_results["items"], ResultType.VIDEOS)
            )
            logger.info(f"Video search: {len(self._results_buffer)} results")
        except APIQuotaExceeded:
            self._youtube_quota_exhausted = True
            logger.warning("YouTube quota exhausted")
        except Exception as e:
            logger.error(f"YouTube search failed: {e}")

        return self._results_buffer[:max_results]

    # Main Smart Search Method
    async def smart_search(
        self,
        query: str,
        max_results: int = 20,
        auto_detect: bool = True,
        include_web: bool = True,
        include_images: bool | None = None,
        include_videos: bool | None = None,
        include_wiki: bool | None = None,
        deep_crawl: bool = False,
        user_id: int | None = None,
    ) -> dict[str, list[SearchResult]]:
        """
        Comprehensive intelligent search across all modalities.
        Automatically detects query intent and searches across web, images, videos, and Wikipedia.

        Args:
            query: Search query
            max_results: Target number of results per category
            auto_detect: Whether to automatically detect query intent
            include_web: Whether to include web search results
            include_images: Whether to include image search (None = auto-detect)
            include_videos: Whether to include video search (None = auto-detect)
            include_wiki: Whether to include Wikipedia (None = auto-detect)
            deep_crawl: Whether to perform deep crawling on top results
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            Dictionary with keys: "web", "images", "videos", "wiki", "academic"
            Each containing a list of SearchResult objects
        """
        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            raise ValueError(
                f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required."
            )

        # Analyze query intent
        intent = (
            self._analyze_query_advanced(query)
            if auto_detect
            else QueryIntent(max_results=max_results)
        )
        logger.info(f"Smart search query analysis: {intent}")

        # Override with explicit flags
        if include_images is not None:
            intent.needs_images = include_images
        if include_videos is not None:
            intent.needs_video = include_videos
        if include_wiki is not None:
            intent.needs_wiki = include_wiki
        if deep_crawl:
            intent.needs_crawl = True
            intent.crawl_depth = 2

        results = {
            "web": [],
            "images": [],
            "videos": [],
            "wiki": [],
            "academic": [],
        }

        # 1. Web Search (using helper method)
        if include_web:
            try:
                engine = intent.optimal_engines[0] if intent.optimal_engines else EngineType.AUTO
                web_results = self.web_search(
                    query=query,
                    max_results=max_results,
                    engine=engine,
                    include_wiki=False,  # Handle wiki separately
                    user_id=user_id
                )

                # Categorize results
                for r in web_results:
                    if r.result_type == ResultType.ACADEMIC:
                        results["academic"].append(r)
                    elif r.result_type == ResultType.WIKI:
                        results["wiki"].append(r)
                    else:
                        results["web"].append(r)

            except Exception as e:
                logger.error(f"Web search failed in smart_search: {e}")

        # 2. Wikipedia Search (if needed and not already included)
        if intent.needs_wiki:
            try:
                wiki_results = self.wiki.search(SearchData(query=query, max_results=3, user_id=user_id))
                wiki_collected = self._collect_from_engine_sync(
                    "wikipedia", wiki_results, ResultType.WIKI
                )
                results["wiki"].extend(wiki_collected)
            except Exception as e:
                logger.warning(f"Wikipedia search failed in smart_search: {e}")

        # 3. Image Search (using helper method)
        if intent.needs_images:
            try:
                image_results = self.image_search(query=query, max_results=max_results, user_id=user_id)
                results["images"].extend(image_results)
            except Exception as e:
                logger.error(f"Image search failed in smart_search: {e}")

        # 4. Video Search (using helper method)
        if intent.needs_video:
            try:
                video_results = self.video_search(query=query, max_results=min(10, max_results), user_id=user_id)
                results["videos"].extend(video_results)
            except Exception as e:
                logger.error(f"Video search failed in smart_search: {e}")

        # 5. Deep crawl if needed
        if intent.needs_crawl and results["web"]:
            top_results = results["web"][: min(5, len(results["web"]))]
            await self._deep_crawl_top_results(top_results)

        # Final trimming to ensure balanced results
        results["web"] = results["web"][:max_results]
        results["images"] = results["images"][:max_results]
        results["videos"] = results["videos"][: min(10, max_results)]
        results["wiki"] = results["wiki"][:3]
        results["academic"] = results["academic"][:max_results]

        logger.info(
            f"Smart search complete: {len(results['web'])} web, {len(results['images'])} images, "
            f"{len(results['videos'])} videos, {len(results['wiki'])} wiki, {len(results['academic'])} academic"
        )
        return results

    async def advanced_smart_search(
        self,
        query: str,
        max_results: int = 20,
        use_ranking: bool = True,
        user_id: int | None = None,
    ) -> dict[str, list[SearchResult]]:
        """
        Enhanced smart search with BM25 + MMR ranking.

        This method first performs a smart_search, then applies advanced ranking
        using FastRanker (BM25 + MMR + trust fusion) to reorder results for
        better relevance and diversity.

        Args:
            query: Search query string
            max_results: Maximum number of results per category
            use_cache: Whether to use cached results
            use_ranking: Whether to apply advanced ranking (set False to skip)
            user_id: Whether to store a perticular request to the affiliated user

        Returns:
            Dictionary with categorized and ranked results:
            {
                "web": [SearchResult, ...],      # Ranked by BM25 + MMR + trust
                "images": [SearchResult, ...],   # Ranked
                "videos": [SearchResult, ...],   # Ranked
                "wiki": [SearchResult, ...],     # Ranked
                "academic": [SearchResult, ...]  # Ranked
            }

        Raises:
            ValueError: If query is invalid
        """
        # Validate input
        if not query or not isinstance(query, str):
            raise ValueError("Query must be a non-empty string")

        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            logger.warning(f"Query too short for advanced search: '{query}'")
            raise ValueError(f"Query must be at least {_QUERY_MINIMUM_LENGTH_LIMIT} characters")

        logger.info(f"Advanced smart search: '{query}' (max_results={max_results}, ranking={use_ranking})")

        # Step 1: Perform standard smart search
        try:
            results = await self.smart_search(query=query, max_results=max_results, user_id=user_id)
        except Exception as e:
            logger.error(f"Smart search failed in advanced_smart_search: {e}")
            raise RuntimeError(f"Failed to perform smart search: {e}") from e

        # If ranking is disabled, just trim and return
        if not use_ranking:
            logger.info("Ranking disabled, returning unranked results")
            results["web"] = results["web"][:max_results]
            results["images"] = results["images"][:max_results]
            results["videos"] = results["videos"][:max_results]
            results["wiki"] = results["wiki"][:max_results]
            results["academic"] = results["academic"][:max_results]
            return results

        # Step 2: Apply advanced ranking to each category
        ranked_results = {}

        for category in ["web", "images", "videos", "wiki", "academic"]:
            category_results = results.get(category, [])

            if not category_results:
                ranked_results[category] = []
                logger.debug(f"No results to rank for category: {category}")
                continue

            try:
                # Extract trust scores for FastRanker
                trust_scores = [float(r.trust_score) for r in category_results]

                # Initialize FastRanker with results and trust scores
                ranker = FastRanker(results=category_results, trust_scores=trust_scores)

                # Get ranked indices
                ranked_indices = ranker.rank(query)

                # Reorder results based on ranking
                ranked_category_results = [category_results[idx] for idx in ranked_indices]

                # Trim to max_results
                ranked_results[category] = ranked_category_results[:max_results]

                logger.info(
                    f"Ranked {len(category_results)} {category} results -> "
                    f"top {len(ranked_results[category])} by BM25+MMR+trust"
                )

            except ValueError as e:
                # FastRanker validation error
                logger.warning(f"Ranking failed for {category}: {e}, using original order")
                ranked_results[category] = category_results[:max_results]

            except Exception as e:
                # Unexpected error during ranking
                logger.error(f"Unexpected error ranking {category} results: {e}")
                # Fallback to original order
                ranked_results[category] = category_results[:max_results]

        logger.info(
            f"Advanced search complete: {len(ranked_results['web'])} web, "
            f"{len(ranked_results['images'])} images, {len(ranked_results['videos'])} videos, "
            f"{len(ranked_results['wiki'])} wiki, {len(ranked_results['academic'])} academic"
        )

        return ranked_results


    # Legacy/Specialized Search Methods
    def search_academic(
        self, query: str, max_results: int = 20, year_min: int | None = None, user_id: int | None = None
    ) -> list[SearchResult]:
        """Academic paper search focused on scholarly sources."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        academic_sites = [
            "arxiv.org",
            "scholar.google.com",
            "pubmed.ncbi.nlm.nih.gov",
            "researchgate.net",
        ]

        for site in academic_sites:
            try:
                ops = (
                    GoogleSearchOperators(query).site(site).filetype("pdf")
                    if site == "arxiv.org"
                    else GoogleSearchOperators(query).site(site)
                )
                if year_min:
                    ops = ops.after(f"{year_min}-01-01")
                results = self.google.search_with_operators(SearchData(query=query, max_results=max_results, user_id=user_id), operators=ops)
                self._results_buffer.extend(
                    self._collect_from_engine_sync(f"academic_{site}", results, ResultType.ACADEMIC)
                )
            except Exception as e:
                logger.debug(f"Academic search on {site} failed: {e}")

        return sorted(
            self._results_buffer,
            key=lambda r: (-r.trust_score, r.metadata.get("published_at", "") or ""),
            reverse=True,
        )[:max_results]

    def search_news(
        self, query: str, max_results: int = 20, recent_days: int = 7, user_id: int | None = None
    ) -> list[SearchResult]:
        """News-focused search with recency filter."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        try:
            news_results = self.ddg.search_news(SearchData(query=query, max_results=max_results, user_id=user_id))
            self._results_buffer.extend(
                self._collect_from_engine_sync("ddg_news", news_results, ResultType.WEB)
            )
        except Exception as e:
            logger.warning(f"DDG news search failed: {e}")

        if recent_days:
            date_after = (datetime.now() - timedelta(days=recent_days)).strftime("%Y-%m-%d")
            try:
                ops = GoogleSearchOperators(query).after(date_after)
                results = self.google.search_with_operators(SearchData(query=query, max_results=max_results, user_id=user_id), operators=ops)
                self._results_buffer.extend(
                    self._collect_from_engine_sync("google_news", results, ResultType.WEB)
                )
            except Exception as e:
                logger.warning(f"Google news search failed: {e}")

        return sorted(
            self._results_buffer,
            key=lambda r: (r.metadata.get("published_at") or "", -r.trust_score),
            reverse=True,
        )[:max_results]

    def search_tech(
        self, query: str, max_results: int = 20, include_github: bool = True, user_id: int | None = None
    ) -> list[SearchResult]:
        """Tech/developer-focused search prioritizing documentation and code repositories."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        tech_sites = ["stackoverflow.com", "developer.mozilla.org", "docs.python.org"]
        if include_github:
            tech_sites.append("github.com")

        for site in tech_sites:
            try:
                ops = GoogleSearchOperators(query).site(site)
                results = self.google.search_with_operators(SearchData(query=query, max_results=8, user_id=user_id), operators=ops)
                self._results_buffer.extend(
                    self._collect_from_engine_sync(f"tech_{site}", results, ResultType.WEB)
                )
            except Exception as e:
                logger.debug(f"Tech search on {site} failed: {e}")

        try:
            tech_query = DuckDuckGoOperators.quick_tech_search(query)
            results = self.ddg.search(SearchData(tech_query, max_results=max_results, user_id=user_id))
            self._results_buffer.extend(
                self._collect_from_engine_sync("ddg_tech", results, ResultType.WEB)
            )
        except Exception as e:
            logger.debug(f"DDG tech search failed: {e}")

        return sorted(self._results_buffer, key=lambda r: (-r.trust_score, r.title.lower()))[
            :max_results
        ]

    # Utility Methods
    async def _deep_crawl_top_results(self, results: list[SearchResult]):
        """Fetch full text for top results — async version"""
        for r in results:
            if r.result_type not in ("web", "pdf", "wiki"):
                continue

            try:
                # We only want to scrape the starting page → max_depth=0, max_pages=1
                scraped_urls = await self.web.scrape(
                    start_url=r.url,
                    max_depth=0,
                    max_pages=1,
                    skip_unchanged=True
                )

                # Optional: log how many pages were actually processed
                # (usually 0 or 1 in this case)
                logger.debug(f"Crawled {len(scraped_urls)} page(s) for {r.url}")

            except Exception as e:
                logger.debug(f"Failed to crawl {r.url}: {e}", exc_info=False)

    def get_full_texts(self, results: list[SearchResult]) -> dict[str, str]:
        """Return {url: plain_text} for already-crawled pages."""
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
        """Build citation-rich context for LLM."""
        context = []
        full_texts = self.get_full_texts(results)

        for i, r in enumerate(results[:12], 1):
            try:
                text = full_texts.get(r.url, r.snippet)
                if text:
                    context.append(
                        f"[{i}] {r.title}\nSource: {r.url} | Trust: {r.trust_score}/100 | Type: {r.result_type}\n{text.strip()}\n"
                    )
            except Exception as e:
                logger.debug(f"Failed to build context for result {i}: {e}")

        final = "\n".join(context)
        return (
            final
            if len(final) <= max_chars
            else final[:max_chars] + "\n\n... (truncated for length)"
        )
