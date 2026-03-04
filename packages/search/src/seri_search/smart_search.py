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

from seri_db.sqlite_manager import manager
from seri_scraper.core import WebScraper
from seri_tools import DictionarySearch, MathSolver
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _ENTITY_COUNT_NUMBER,
    _HIGH_WORD_COUNT,
    _QUERY_MINIMUM_LENGTH_LIMIT,
    _SMALL_WORD_COUNT,
    DICTIONARY_PREFIXES,
    DICTIONARY_TRIGGERS,
    ENTITY_HONORIFICS,
    INFOBOX_BLACKLIST,
    INFOBOX_ENTITY_TRIGGERS,
    INFOBOX_PREFIXES,
    MATH_AMBIGUOUS,
    MATH_STRONG,
    MATH_WEAK,
    PREFIXES,
    STOP_WORDS,
    SUFFIXES,
    TIER_1_DOMAINS,
    TIER_2_DOMAINS,
    TIER_3_DOMAINS,
    WORD_PROBLEM_SIGNALS,
)
from seri_utils.error import APIQuotaExceeded, RobotsTxtBlocked
from seri_utils.models import (
    EngineType,
    MathSolution,
    QueryIntent,
    ResultType,
    SearchData,
    SearchResult,
)

from .duckduckgo import DuckDuckGoOperators, DuckDuckGoSearch
from .fastrank import FastRanker
from .google import GoogleSearch, GoogleSearchOperators
from .wikidata import WikidataSearch
from .wikipedia import WikipediaSearch
from .youtube import YouTubeSearch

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
        self.db = manager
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

    def _is_likely_named_entity(self, words: list[str], q: str, original_query: str) -> bool:
        """
        Heuristic: detect if the query refers to a proper noun / named entity
        suitable for a Wikipedia infobox lookup.

        Args:
            words:          pre-split lowercased words (from q)
            q:              lowercased query string
            original_query: raw query before lowercasing (needed for title-case check)
        """
        if not words:
            return False

        # Honorific as first word is a strong signal
        if words[0] in ENTITY_HONORIFICS:
            return True

        # Title-case check on original (lowercasing destroys the signal)
        original_words = [w for w in original_query.split() if w]
        title_case_count = sum(1 for w in original_words if w[0].isupper())
        total = len(original_words)

        # Single capitalised word — "Python", "France", "Einstein"
        if total == 1 and title_case_count == 1:
            return True

        # Most words capitalised → proper name or titled entity
        if total >= 2 and title_case_count >= total - 1:
            return True

        # Entity keyword anywhere in query
        return any(trigger in q for trigger in INFOBOX_ENTITY_TRIGGERS)

    def _classify_query_type(self, query: str) -> str:
        """
        Classifies a query into one of the following types.

        Returns:
            "dictionary"   - single word or short definition lookup
            "math"         - pure calculation or expression
            "word_problem" - narrative math problem
            "infobox"      - wikipedia entity / infobox lookup
            "search"       - general web/knowledge search
        """
        q = query.lower().strip()
        words = q.split()
        word_count = len(words)

        # Dictionary signals
        has_dict_trigger = any(t in q for t in DICTIONARY_TRIGGERS)
        has_dict_prefix = q.startswith(DICTIONARY_PREFIXES)
        is_short = word_count <= 4

        # Bare single word or "define <word>" / "meaning <word>"
        is_bare_lookup = (
            word_count == 1
            or (word_count == 2 and words[0] in {"define", "meaning", "spell", "pronounce", "means"})
        )

        # Infobox signals
        # "who is X" / "Albert Einstein" should be infobox, not dictionary
        is_named_entity = self._is_likely_named_entity(words, q, query)
        has_infobox_prefix = q.startswith(INFOBOX_PREFIXES)

        if query.lower().strip() in INFOBOX_BLACKLIST:
            is_named_entity = False
            has_infobox_prefix = False

        # - bare proper name:  "Albert Einstein"     → is_named_entity=True,  no prefix needed
        # - prefixed query:    "who is Elon Musk"    → has_infobox_prefix=True, entity confirmed
        # - entity trigger:    "python programming language" → is_named_entity=True via trigger
        # Guard: never steal a dict lookup ("meaning of X", "define X", single bare word)
        if (is_named_entity or has_infobox_prefix) and not has_dict_trigger and not is_bare_lookup:
            return "infobox"

        if is_bare_lookup or (is_short and (has_dict_trigger or has_dict_prefix)):
            return "dictionary"

        # Math / calculation signals
        has_numbers   = bool(re.search(r'\b\d+\.?\d*\b', q))  # whole numbers only, avoids version strings
        has_operators = bool(re.search(r'(?<![a-zA-Z])[+\-*/^=](?![a-zA-Z])', q))  # avoids hyphenated words
        has_strong    = any(t in q for t in MATH_STRONG)
        has_weak      = any(t in q for t in MATH_WEAK)
        has_ambiguous = any(t in q for t in MATH_AMBIGUOUS)

        # Strong math word alone is enough
        is_math = (
            has_strong
            or (has_numbers and has_operators)
            or (has_numbers and has_weak)
            or (has_operators and has_weak)
        )

        # Ambiguous words only count with number + operator together
        if not is_math and has_ambiguous:
            is_math = has_numbers and has_operators

        if is_math:
            # Determine subtype
            has_word_problem_signal = any(t in q for t in WORD_PROBLEM_SIGNALS)
            is_narrative = has_word_problem_signal or word_count > 8

            # Override: short expressions are always pure math regardless
            is_pure_expression = bool(re.search(r'\d+\s*[+\-*/^]\s*\d+', q))
            if is_pure_expression:
                return "math"
            return "word_problem" if is_narrative else "math"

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
                thumbnail = None
                if source == "youtube":
                    thumbnail = r.get('raw', '').get('snippet', '').get('thumbnails', '').get('high', '').get('url', None)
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
                        thumbnail=thumbnail or None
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

    def extract_word(self, query: str) -> str | None:
        """
        Extracts the key word/phrase from a natural language query.

        Args:
            query: Raw user query string.

        Returns:
            Extracted word or phrase, or None if extraction fails.
        """
        text = query.lower().strip()

        # Strip punctuation at the end (e.g. "what is a dog?")
        text = re.sub(r"[^\w\s]+$", "", text).strip()

        # Remove known prefixes
        for prefix in PREFIXES:
            text, n = re.subn(r"^" + prefix, "", text)
            if n:
                break  # Only strip one prefix

        # Remove known suffixes
        for suffix in SUFFIXES:
            text, n = re.subn(suffix + r"$", "", text)
            if n:
                break  # Only strip one suffix

        # Remove any remaining leading/trailing stop words
        words = text.strip().split()
        while words and words[0] in STOP_WORDS:
            words.pop(0)
        while words and words[-1] in STOP_WORDS:
            words.pop()

        return " ".join(words) if words else None

    def get_page_content(
        self,
        url: str,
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
        # 1. Fast path: check cache first
        cached = self.db.get_scraped_page(url)
        if cached:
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
            scraped_urls = self.web.scrape(
                url=url,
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
            fresh = self.db.get_scraped_page(url)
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

    def get_page_content_lazy(
        self,
        url: str,
    ) -> dict[str, Any] | None:
        """Even stricter version: only the exact page, aggressive timeout."""
        return self.get_page_content(
            url=url,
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
                ddg_results = self.ddg.search(SearchData(query, max_results=min(max_results, 10), user_id=user_id))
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
                            source="images",
                            trust_score=calculate_trust_score(domain, ResultType.IMAGES),
                            result_type=ResultType.IMAGES,
                            thumbnail=img.get('thumbnail', None)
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
    def smart_search(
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
            self._deep_crawl_top_results(top_results)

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

    def advanced_smart_search(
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
            results = self.smart_search(query=query, max_results=max_results, user_id=user_id)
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

    def auto_search(
        self,
        query: str,
        max_results: int = 10,
        include_web: bool = True,
        include_images: bool | None = False,
        include_videos: bool | None = False,
        include_wiki: bool | None = False,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """
        Smart auto-router: dictionary/math/infobox for simple queries, full smart_search otherwise.
        If include_images/videos/wiki are True, forces smart_search (with media enabled).

        Args:
            query: Search query
            max_results: Target number of results per category
            include_web: Whether to include web search results
            include_images: Whether to include image search (None = auto-detect)
            include_videos: Whether to include video search (None = auto-detect)
            include_wiki: Whether to include Wikipedia (None = auto-detect)
            user_id: Whether to store a particular request to the affiliated user.

        Returns:
            Dictionary of {'mode': 'dictionary|math|infobox|search', result: dict[str, Any]}
        """
        query = query.strip()
        if not query:
            return {"mode": "error", "error": "Query cannot be empty"}

        query_type = self._classify_query_type(query)
        logger.info(f"Auto-detected query type: {query_type} for '{query}'")

        has_media_request = include_images or include_videos or include_wiki

        # Case 1: Pure dictionary/math → only if no media requested
        if query_type == "dictionary" and not has_media_request:
            word = self.extract_word(query) or query.strip()
            try:
                return {
                    "mode": "dictionary",
                    "word": word,
                    "result": self.dictionary.get_definition(word)
                }
            except Exception as e:
                logger.error(f"Dictionary failed for '{word!r}', falling back to search: {e}")
                # Don't error out — fallback to search

        elif query_type in ("math", "word_problem") and not has_media_request:
            try:
                response = self.math_solver.calculate(
                    query,
                    mode = query_type if query_type != 'math' else 'auto'
                )
                return {
                    "mode": query_type,
                    "result": response.to_dict() if isinstance(response, MathSolution) else response.solutions[0].to_dict()
                }
            except Exception as e:
                logger.error(f"Math solver failed for '{query!r}', falling back to search: {e}")
                # fallback

        elif query_type == 'infobox' and not has_media_request:
            try:
                resolved_title = self.wiki.resolve_wikipedia_title(query, user_id=user_id)
                logger.info(f"Infobox title resolved: {query!r} → {resolved_title!r}")
                return {
                    'mode': 'infobox',
                    "result": self.wiki.get_infobox_with_summary(title=resolved_title, user_id=user_id)
                }
            except Exception as e:
                logger.error(f"Wikipedia Infobox failed for '{query!r}', falling back to search: {e}'")
                # fallback

        # Case 2: Media requested OR general search OR fallback
        # mode = "search" if query_type == "search" or has_media_request else 'search'
        try:
            smart_result = self.smart_search(
                query=query,
                max_results=max_results,
                include_web=include_web,
                include_images=include_images,
                include_videos=include_videos,
                include_wiki=include_wiki,
                user_id=user_id,
            )
            return {"mode": 'search', "result": smart_result}
        except Exception as e:
            logger.error(f"Smart search fallback failed: {e}")
            return {"mode": 'search', "error": str(e), "result": None}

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
    def _deep_crawl_top_results(self, results: list[SearchResult]):
        """Fetch full text for top results — async version"""
        for r in results:
            if r.result_type not in ("web", "pdf", "wiki"):
                continue

            try:
                # We only want to scrape the starting page → max_depth=0, max_pages=1
                scraped_urls = self.web.scrape(
                    url=r.url,
                    skip_unchanged=True
                )

                # Optional: log how many pages were actually processed
                # (usually 0 or 1 in this case)
                if not scraped_urls:
                    return
                logger.debug(f"Crawled {len(scraped_urls)} page(s) for {r.url}")

            except Exception as e:
                logger.debug(f"Failed to crawl {r.url}: {e}", exc_info=False)

    def get_full_texts(self, results: list[SearchResult]) -> dict[str, str]:
        """Return {url: plain_text} for already-crawled pages."""
        texts = {}
        for r in results:
            try:
                cached = self.db.get_scraped_page(r.url)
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
