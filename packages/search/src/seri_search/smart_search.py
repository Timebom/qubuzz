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
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlparse

from seri_scraper.core import WebScraper
from seri_utils.config import (
    _ENTITY_COUNT_NUMBER,
    _HIGH_WORD_COUNT,
    _QUERY_MINIMUM_LENGTH_LIMIT,
    _SMALL_WORD_COUNT,
    SettingsConfig,
)
from seri_utils.error import APIQuotaExceeded

from .duckduckgo import DuckDuckGoOperators, DuckDuckGoSearch
from .google import GoogleSearch, GoogleSearchOperators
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
    source: str
    trust_score: int
    published_at: str | None = None
    result_type: str = "web"

    def __post_init__(self):
        if not self.domain:
            try:
                self.domain = urlparse(self.url).netloc.lower()
            except Exception:
                self.domain = ""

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
    optimal_engines: list[str] = field(default_factory=lambda: ["google", "ddg"])
    search_strategy: str = "targeted"
    rank_by: list[str] = field(default_factory=lambda: ["trust_score", "date"])
    prioritize_sources: list[str] = field(default_factory=list)
    cache_ttl_hours: int = 24

    def __repr__(self):
        return (f"QueryIntent(type={self.primary_type}, confidence={self.confidence:.2f}, "
                f"complexity={self.complexity}, question={self.question_type}, max_results={self.max_results})")

TIER_1_DOMAINS = {"arxiv.org", "pubmed.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov", "nature.com", "sciencedirect.com",
                   "science.org", "pnas.org", "doi.org", "biorxiv.org", "medrxiv.org", "researchgate.net",
                   "who.int", "cdc.gov", "nih.gov", "fda.gov", "esa.int", "nasa.gov", "jstor.org",
                   "ieeexplore.ieee.org", "acm.org", "springer.com", "ssrn.com", "repec.org", "nber.org",
                   "cell.com", "thelancet.com", "wikipedia.org", "wikidata.org", "wikimedia.org",
                   "britannica.com", "loc.gov", "archives.gov", "sec.gov", "federalregister.gov",
                   "congress.gov", "un.org", "europa.eu", "gov.uk", "whitehouse.gov", "plos.org",
                   "mdpi.com", "frontiersin.org", "elifesciences.org", "openaccess.org", "doaj.org", "core.ac.uk"}

TIER_2_DOMAINS = {"nytimes.com", "washingtonpost.com", "theguardian.com", "bbc.com", "bbc.co.uk", "reuters.com",
                   "apnews.com", "npr.org", "wsj.com", "bloomberg.com", "economist.com", "ft.com",
                   "usatoday.com", "time.com", "technologyreview.com", "wired.com", "newscientist.com",
                   "arstechnica.com", "sciencedaily.com", "phys.org", "scientificamerican.com",
                   "spectrum.ieee.org", "stackoverflow.com", "github.com", "gitlab.com", "docs.python.org",
                   "developer.mozilla.org", "w3.org", "ietf.org", "rfc-editor.org"}

TIER_3_DOMAINS = {".edu", ".ac.uk", ".edu.au", ".ac.in", "google.com", "microsoft.com", "apple.com", "ibm.com",
                   "amazon.com", "meta.com", "netflix.com", "nvidia.com", "intel.com", "amd.com", "medium.com",
                   "dev.to", "hackernoon.com", "freecodecamp.org", "kaggle.com", "towardsdatascience.com",
                   "kdnuggets.com", "coursera.org", "edx.org", "khanacademy.org", "udacity.com", "quora.com",
                   "mathoverflow.net", "stackexchange.com"}

def calculate_trust_score(domain: str, result_type: str = "web") -> int:
    domain = domain.lower()
    if any(t1 in domain for t1 in TIER_1_DOMAINS): return 100
    if any(t2 in domain for t2 in TIER_2_DOMAINS): return 90
    if any(t3 in domain for t3 in TIER_3_DOMAINS): return 80
    if result_type in ("wiki", "paper"): return 85
    if result_type == "pdf": return 75
    if result_type == "video": return 70
    return 60

class SmartSearch:
    def __init__(self, config: SettingsConfig | None = None):
        self.config = config or SettingsConfig()
        self.google = GoogleSearch(self.config)
        self.ddg = DuckDuckGoSearch(self.config)
        self.wiki = WikipediaSearch(self.config)
        self.wikidata = WikidataSearch(self.config)
        self.youtube = YouTubeSearch(config=self.config) if self.config.youtube_api_key else None
        self.web = WebScraper(self.config)
        self._seen_urls = set()
        self._results_buffer: list[SearchResult] = []
        self._youtube_quota_exhausted = False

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
        temporal_keywords = {"recent", "latest", "today", "yesterday", "news", "current", "now", "2024", "2025"}
        if any(kw in q_lower for kw in temporal_keywords):
            intent.temporal = "recent"
        elif any(kw in q_lower for kw in ["history", "historical", "past", "ancient"]):
            intent.temporal = "historical"

        # Complexity scoring
        word_count = len(words)
        intent.complexity = "complex" if word_count > _HIGH_WORD_COUNT else "simple" if word_count < _SMALL_WORD_COUNT else "moderate"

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
        intent.max_results = 30 if intent.complexity == "complex" else 15 if intent.complexity == "moderate" else 10
        intent.needs_wiki = intent.primary_type in ("person", "general") or intent.question_type in ("who", "what")
        intent.needs_video = intent.primary_type == "video" or "video" in q_lower
        intent.needs_images = intent.primary_type == "image" or any(kw in q_lower for kw in image_kw)
        intent.needs_crawl = intent.complexity == "complex"
        intent.crawl_depth = 2 if intent.complexity == "complex" else 1 if intent.complexity == "moderate" else 0

        # Engine preferences
        if intent.primary_type == "academic":
            intent.optimal_engines = ["google", "ddg"]
            intent.prioritize_sources = ["arxiv.org", "scholar.google.com", "pubmed"]
        elif intent.primary_type == "news":
            intent.optimal_engines = ["ddg", "google"]
            intent.rank_by = ["date", "trust_score"]
        elif intent.primary_type == "tech":
            intent.optimal_engines = ["google", "ddg"]
            intent.prioritize_sources = ["stackoverflow.com", "github.com"]

        # Cache strategy
        intent.cache_ttl_hours = 1 if intent.temporal == "recent" else 168 if intent.temporal == "historical" else 24

        return intent

    def _collect_from_engine_sync(self, source: str, results: list[dict[str, Any]], result_type: str) -> list[SearchResult]:
        collected = []
        for r in results:
            url = r.get("url", "")
            if not url or url in self._seen_urls:
                continue
            self._seen_urls.add(url)

            try:
                domain = urlparse(url).netloc.lower()
                collected.append(SearchResult(
                    title=r.get("title", "")[:200],
                    url=url,
                    snippet=r.get("snippet", r.get("description", ""))[:500],
                    domain=domain,
                    source=source,
                    trust_score=calculate_trust_score(domain, result_type),
                    published_at=r.get("published_at"),
                    result_type=result_type,
                ))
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
                    keys.append(r.published_at or "")
                elif criterion == "title":
                    keys.append(r.title.lower())
            return tuple(keys)

        return sorted(self._results_buffer, key=sort_key, reverse=("date" in rank_by))

    # ============================================================================
    # NEW: Helper Methods - web_search(), image_search(), video_search()
    # ============================================================================

    def web_search(
        self,
        query: str,
        max_results: int = 20,
        engine: Literal["google", "ddg", "auto"] = "auto",
        include_wiki: bool = True,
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
            raise ValueError(f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required.")

        self._seen_urls.clear()
        self._results_buffer.clear()

        # Wikipedia search if requested
        if include_wiki:
            try:
                wiki_results = self.wiki.search(query, limit=3)
                self._results_buffer.extend(self._collect_from_engine_sync("wikipedia", wiki_results, "wiki"))
            except Exception as e:
                logger.warning(f"Wikipedia search failed: {e}")

        # Determine which engine to use
        selected_engine = engine
        if engine == "auto":
            # Try Google first, fallback to DuckDuckGo if unavailable
            selected_engine = "google" if self.google else "ddg"

        # Perform search with selected engine
        if selected_engine == "google":
            try:
                google_results = self.google.search(query, limit=max_results)
                self._results_buffer.extend(self._collect_from_engine_sync("google", google_results, "web"))
                logger.info(f"Web search using Google: {len(self._results_buffer)} results")
            except APIQuotaExceeded:
                logger.warning("Google API quota exceeded, falling back to DuckDuckGo")
                selected_engine = "ddg"
            except Exception as e:
                logger.error(f"Google search failed: {e}, falling back to DuckDuckGo")
                selected_engine = "ddg"

        if selected_engine == "ddg":
            try:
                ddg_results = self.ddg.search(query, limit=max_results)
                self._results_buffer.extend(self._collect_from_engine_sync("ddg", ddg_results, "web"))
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
            raise ValueError(f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required.")

        self._seen_urls.clear()
        self._results_buffer.clear()

        try:
            img_results = self.ddg.search_images(query, limit=max_results)
            for img in img_results:
                url = img.get("url", "")
                if not url or url in self._seen_urls:
                    continue
                self._seen_urls.add(url)

                try:
                    domain = urlparse(url).netloc.lower()
                    self._results_buffer.append(SearchResult(
                        title=img.get("title", "")[:200],
                        url=url,
                        snippet=img.get("source", "")[:500],
                        domain=domain,
                        source="ddg_images",
                        trust_score=calculate_trust_score(domain, "image"),
                        result_type="image",
                    ))
                except Exception as e:
                    logger.debug(f"Failed to parse image result: {e}")

            logger.info(f"Image search: {len(self._results_buffer)} results")
        except Exception as e:
            logger.error(f"Image search failed: {e}")

        return self._results_buffer[:max_results]

    def video_search(
        self,
        query: str,
        max_results: int = 20,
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
            raise ValueError(f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required.")

        self._seen_urls.clear()
        self._results_buffer.clear()

        if not self.youtube:
            logger.warning("YouTube API key not configured, video search unavailable")
            return []

        if self._youtube_quota_exhausted:
            logger.warning("YouTube quota exhausted for this session")
            return []

        try:
            yt_results = self.youtube.search(query, max_results=max_results)
            self._results_buffer.extend(self._collect_from_engine_sync("youtube", yt_results["items"], "video"))
            logger.info(f"Video search: {len(self._results_buffer)} results")
        except APIQuotaExceeded:
            self._youtube_quota_exhausted = True
            logger.warning("YouTube quota exhausted")
        except Exception as e:
            logger.error(f"YouTube search failed: {e}")

        return self._results_buffer[:max_results]

    # ============================================================================
    # NEW: Main Smart Search Method
    # ============================================================================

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

        Returns:
            Dictionary with keys: "web", "images", "videos", "wiki", "academic"
            Each containing a list of SearchResult objects
        """
        if len(query.strip()) < _QUERY_MINIMUM_LENGTH_LIMIT:
            raise ValueError(f"Query too short. Minimum {_QUERY_MINIMUM_LENGTH_LIMIT} characters required.")

        # Analyze query intent
        intent = self._analyze_query_advanced(query) if auto_detect else QueryIntent(max_results=max_results)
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
                engine = intent.optimal_engines[0] if intent.optimal_engines else "auto"
                web_results = self.web_search(
                    query=query,
                    max_results=max_results,
                    engine=engine,
                    include_wiki=False,  # Handle wiki separately
                )

                # Categorize results
                for r in web_results:
                    if r.result_type == "paper":
                        results["academic"].append(r)
                    elif r.result_type == "wiki":
                        results["wiki"].append(r)
                    else:
                        results["web"].append(r)

            except Exception as e:
                logger.error(f"Web search failed in smart_search: {e}")

        # 2. Wikipedia Search (if needed and not already included)
        if intent.needs_wiki:
            try:
                wiki_results = self.wiki.search(query, limit=3)
                wiki_collected = self._collect_from_engine_sync("wikipedia", wiki_results, "wiki")
                results["wiki"].extend(wiki_collected)
            except Exception as e:
                logger.warning(f"Wikipedia search failed in smart_search: {e}")

        # 3. Image Search (using helper method)
        if intent.needs_images:
            try:
                image_results = self.image_search(query=query, max_results=max_results)
                results["images"].extend(image_results)
            except Exception as e:
                logger.error(f"Image search failed in smart_search: {e}")

        # 4. Video Search (using helper method)
        if intent.needs_video:
            try:
                video_results = self.video_search(query=query, max_results=min(10, max_results))
                results["videos"].extend(video_results)
            except Exception as e:
                logger.error(f"Video search failed in smart_search: {e}")

        # 5. Deep crawl if needed
        if intent.needs_crawl and results["web"]:
            top_results = results["web"][:min(5, len(results["web"]))]
            self._deep_crawl_top_results_sync(top_results)

        # Final trimming to ensure balanced results
        results["web"] = results["web"][:max_results]
        results["images"] = results["images"][:max_results]
        results["videos"] = results["videos"][:min(10, max_results)]
        results["wiki"] = results["wiki"][:3]
        results["academic"] = results["academic"][:max_results]

        logger.info(
            f"Smart search complete: {len(results['web'])} web, {len(results['images'])} images, "
            f"{len(results['videos'])} videos, {len(results['wiki'])} wiki, {len(results['academic'])} academic"
        )
        return results

    # ============================================================================
    # Legacy/Specialized Search Methods
    # ============================================================================

    def search_academic(self, query: str, max_results: int = 20, year_min: int | None = None) -> list[SearchResult]:
        """Academic paper search focused on scholarly sources."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        academic_sites = ["arxiv.org", "scholar.google.com", "pubmed.ncbi.nlm.nih.gov", "researchgate.net"]

        for site in academic_sites:
            try:
                ops = GoogleSearchOperators(query).site(site).filetype("pdf") if site == "arxiv.org" else GoogleSearchOperators(query).site(site)
                if year_min:
                    ops = ops.after(f"{year_min}-01-01")
                results = self.google.search_with_operators("", operators=ops, limit=10)
                self._results_buffer.extend(self._collect_from_engine_sync(f"academic_{site}", results, "paper"))
            except Exception as e:
                logger.debug(f"Academic search on {site} failed: {e}")

        return sorted(self._results_buffer, key=lambda r: (-r.trust_score, r.published_at or ""), reverse=True)[:max_results]

    def search_news(self, query: str, max_results: int = 20, recent_days: int = 7) -> list[SearchResult]:
        """News-focused search with recency filter."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        try:
            news_results = self.ddg.search_news(query, limit=max_results)
            self._results_buffer.extend(self._collect_from_engine_sync("ddg_news", news_results, "web"))
        except Exception as e:
            logger.warning(f"DDG news search failed: {e}")

        if recent_days:
            date_after = (datetime.now() - timedelta(days=recent_days)).strftime("%Y-%m-%d")
            try:
                ops = GoogleSearchOperators(query).after(date_after)
                results = self.google.search_with_operators("", operators=ops, limit=max_results)
                self._results_buffer.extend(self._collect_from_engine_sync("google_news", results, "web"))
            except Exception as e:
                logger.warning(f"Google news search failed: {e}")

        return sorted(self._results_buffer, key=lambda r: (r.published_at or "", -r.trust_score), reverse=True)[:max_results]

    def search_tech(self, query: str, max_results: int = 20, include_github: bool = True) -> list[SearchResult]:
        """Tech/developer-focused search prioritizing documentation and code repositories."""
        self._seen_urls.clear()
        self._results_buffer.clear()

        tech_sites = ["stackoverflow.com", "developer.mozilla.org", "docs.python.org"]
        if include_github:
            tech_sites.append("github.com")

        for site in tech_sites:
            try:
                ops = GoogleSearchOperators(query).site(site)
                results = self.google.search_with_operators("", operators=ops, limit=8)
                self._results_buffer.extend(self._collect_from_engine_sync(f"tech_{site}", results, "web"))
            except Exception as e:
                logger.debug(f"Tech search on {site} failed: {e}")

        try:
            tech_query = DuckDuckGoOperators.quick_tech_search(query)
            results = self.ddg.search(tech_query, limit=max_results)
            self._results_buffer.extend(self._collect_from_engine_sync("ddg_tech", results, "web"))
        except Exception as e:
            logger.debug(f"DDG tech search failed: {e}")

        return sorted(self._results_buffer, key=lambda r: (-r.trust_score, r.title.lower()))[:max_results]

    # ============================================================================
    # Utility Methods
    # ============================================================================

    def _deep_crawl_top_results_sync(self, results: list[SearchResult]):
        """Fetch full text for top results."""
        for r in results:
            if r.result_type in ("web", "pdf", "wiki"):
                try:
                    for _ in self.web.scrape(r.url, max_depth=0, max_pages=1):
                        break
                except Exception as e:
                    logger.debug(f"Failed to crawl {r.url}: {e}")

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
                    context.append(f"[{i}] {r.title}\nSource: {r.url} | Trust: {r.trust_score}/100 | Type: {r.result_type}\n{text.strip()}\n")
            except Exception as e:
                logger.debug(f"Failed to build context for result {i}: {e}")

        final = "\n".join(context)
        return final if len(final) <= max_chars else final[:max_chars] + "\n\n... (truncated for length)"
