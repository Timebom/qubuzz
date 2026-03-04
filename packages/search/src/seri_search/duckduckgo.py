# Copyright 2025 Timebom (Shvet Saravade)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Advanced DuckDuckGo search using ddgs library.

Mirrors Google.py structure: API-style fast path + rich features + fallback.

Features:
- Text search with multi-engine support
- Images, Videos, News, Maps, Books results
- Region/language support
- Rich metadata extraction
- Unified DuckDuckGoSearch facade (API → fallback)
"""

import json
import logging
import random
import time
from datetime import datetime, timedelta
from typing import Any

from ddgs import DDGS
from seri_db import SQLiteManager
from seri_db.sqlite_manager import manager
from seri_scraper.core import WebScraper
from seri_scraper.robots import can_fetch
from seri_utils.config import SettingsConfig
from seri_utils.constant import _MAX_RESULT_LIMIT
from seri_utils.error import DatabaseError, ScraperException
from seri_utils.models import SearchData

logger = logging.getLogger(__name__)

# Category query boosters (used when no strict category exists)
CATEGORY_PREFIXES = {
    "books": "book OR novel OR author OR isbn OR goodreads",
    "entertainment": "movie OR tv show OR netflix OR celebrity OR music OR album",
    "games": "video game OR gaming OR playstation OR xbox OR nintendo OR steam",
    "history": "history OR historical OR ancient OR war OR timeline OR biography",
    "other": "",
}

# DuckDuckGo supported regions (sample)
REGIONS = {
    "us": "us-en",
    "uk": "uk-en",
    "in": "in-en",
    "ca": "ca-en",
    "au": "au-en",
    "de": "de-de",
    "fr": "fr-fr",
}


class DuckDuckGoOperators:
    """
    DuckDuckGo Search Operators builder (DuckDuckGo supports most Google operators).

    Examples:
        ops = DuckDuckGoOperators("privacy")
        query = ops.site("eff.org").filetype("pdf").build()
        # Result: privacy site:eff.org filetype:pdf
    """

    def __init__(self, base_query: str = ""):
        self.parts = [base_query] if base_query else []

    def exact_phrase(self, phrase: str) -> "DuckDuckGoOperators":
        """Match exact phrase: "your phrase" """
        self.parts.append(f'"{phrase}"')
        return self

    def exclude(self, term: str) -> "DuckDuckGoOperators":
        """Exclude term: -term"""
        self.parts.append(f"-{term}")
        return self

    def or_terms(self, term1: str, term2: str) -> "DuckDuckGoOperators":
        """Either term: term1 OR term2"""
        self.parts.append(f"({term1} OR {term2})")
        return self

    def site(self, domain: str) -> "DuckDuckGoOperators":
        """Search within site: site:example.com"""
        self.parts.append(f"site:{domain}")
        return self

    def filetype(self, ext: str) -> "DuckDuckGoOperators":
        """Search for filetype: filetype:pdf"""
        self.parts.append(f"filetype:{ext}")
        return self

    def intitle(self, text: str) -> "DuckDuckGoOperators":
        """Term in title: intitle:text"""
        self.parts.append(f"intitle:{text}")
        return self

    def inurl(self, text: str) -> "DuckDuckGoOperators":
        """Term in URL: inurl:text"""
        self.parts.append(f"inurl:{text}")
        return self

    def region(self, region_code: str) -> "DuckDuckGoOperators":
        """Search specific region: region:us-en"""
        self.parts.append(f"region:{region_code}")
        return self

    def related(self, url: str) -> "DuckDuckGoOperators":
        """Find related sites: related:example.com"""
        self.parts.append(f"related:{url}")
        return self

    def cache(self, url: str) -> "DuckDuckGoOperators":
        """Show cached version: cache:example.com"""
        self.parts.append(f"cache:{url}")
        return self

    def wildcard(self, pattern: str) -> "DuckDuckGoOperators":
        """Wildcard: use * in pattern"""
        self.parts.append(pattern)
        return self

    def add_raw(self, operator: str) -> "DuckDuckGoOperators":
        """Add raw operator string"""
        self.parts.append(operator)
        return self

    def build(self) -> str:
        """Build final query string"""
        return " ".join(self.parts)

    @staticmethod
    def quick_pdf_search(query: str, site: str | None = None) -> str:
        """Quick helper: search for PDFs"""
        ops = DuckDuckGoOperators(query).filetype("pdf")
        if site:
            ops.site(site)
        return ops.build()

    @staticmethod
    def quick_privacy_search(query: str) -> str:
        """Quick helper: privacy-focused sources"""
        return (
            DuckDuckGoOperators(query)
            .add_raw(
                f"({query} site:eff.org) OR ({query} site:privacytools.io) OR ({query} site:torproject.org)"
            )
            .build()
        )

    @staticmethod
    def quick_tech_search(query: str) -> str:
        """Quick helper: tech/dev sources"""
        return (
            DuckDuckGoOperators(query)
            .add_raw(
                f"({query} site:stackoverflow.com) OR ({query} site:github.com) OR ({query} site:dev.to)"
            )
            .build()
        )


class _DuckDuckGoBase:
    """Shared caching, delays, robots logic"""

    def __init__(self, config: SettingsConfig | None = None):
        self.config = config or SettingsConfig()
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}") from e
        self._check_robots()

    def _check_robots(self):
        """Check robots.txt compliance"""
        if not can_fetch("https://duckduckgo.com", user_agent=self.config.user_agent):
            logger.warning("DuckDuckGo blocked by robots.txt – ddgs usually bypasses this")

    def _is_cache_valid(self, query: str, **kwargs) -> bool:
        """
        Check if cache is valid for given query.

        Args:
            query: Raw user query
            **kwargs: Additional params (kind, limit, region, backend, etc.)
        """
        try:
            cached_data = self.db.get_request("duckduckgo", query, **kwargs)
            if not cached_data:
                return False

            data = json.loads(cached_data)
            cached_at_str = data.get("cached_at")

            if not cached_at_str:
                return False

            cached_at = datetime.fromisoformat(cached_at_str)
            is_valid = (datetime.now() - cached_at) < timedelta(hours=self.config.cache_ttl_hours)

            if is_valid:
                logger.debug(f"Cache HIT: {query[:50]}")
            else:
                logger.debug(f"Cache EXPIRED: {query[:50]}")

            return is_valid

        except Exception as e:
            logger.debug(f"Cache check error: {e}")
            return False

    def _cache_get(self, query: str, **kwargs) -> dict[str, Any] | None:
        """
        Get cached data for query.

        Args:
            query: Raw user query
            **kwargs: Additional params for cache key

        Returns:
            Parsed dict or None
        """
        try:
            cached_data = self.db.get_request("duckduckgo", query, **kwargs)
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception as e:
            logger.debug(f"Cache retrieval error: {e}")
            return None

    def _cache_save(self, query: str, data: dict[str, Any], user_id: int | None = None, **kwargs) -> None:
        """
        Save data to cache.

        Args:
            query: Raw user query
            data: Data to cache
            **kwargs: Additional params for cache key
        """
        try:
            # Add timestamp to data
            data["cached_at"] = datetime.now().isoformat()

            # SQLiteManager will auto-generate cache_key internally
            self.db.save_request("duckduckgo", query, json.dumps(data), user_id=user_id, **kwargs)
            logger.debug(f"Cached: {query[:50]}")

        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")

    def _random_delay(self, min_delay: float = 0.5, jitter: float = 1.0):
        """Add random delay for anti-detection"""
        delay = min_delay + random.uniform(0, jitter)
        logger.debug(f"DDG Anti-detection delay: {delay:.2f}s")
        time.sleep(delay)


class DuckDuckGoAPI(_DuckDuckGoBase):
    """
    High-quality, fast path using ddgs with rich results.
    """

    def __init__(self, config: SettingsConfig | None = None):
        super().__init__(config)
        try:
            # Initialize ddgs with proper parameters for v9.x
            self.ddgs = DDGS(
                proxy=getattr(config, "proxies", None) if config else None, timeout=20, verify=True
            )
        except Exception as e:
            logger.error(f"Failed to initialize DDGS: {e}")
            self.ddgs = None

    def _build_query(self, query: str, category: str) -> str:
        prefix = CATEGORY_PREFIXES.get(category.lower(), "")
        return f"{query} {prefix}".strip() if prefix else query

    def search(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Main text search with multi-engine backend support.

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                region: Region code (us-en, uk-en, etc.).
                backend: Search engine backend (duckduckgo, google, brave, etc.).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results: title, url, snippet, source.

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the DuckDuckGo API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_images(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if (
            not isinstance(search_data.max_results, int)
            or search_data.max_results <= 0
            or search_data.max_results > _MAX_RESULT_LIMIT - 20
        ):
            raise ValueError("Max Results must be an integer between 1 and 30")

        if not self.ddgs:
            logger.error("DDGS not initialized")
            raise ScraperException("DuckDuckGo API not available")

        full_query = self._build_query(search_data.query, search_data.category)

        # Cache parameters (SQLiteManager handles key generation)
        cache_params = {
            "kind": "search",
            "category": search_data.category,
            "max_results": search_data.max_results,
            "region": search_data.region,
            "backend": search_data.backend,
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] DuckDuckGo: '{search_data.query}'")
                return cached.get("results", [])

        limit = max(1, min(search_data.max_results, 30))

        # Add delay before request
        self._random_delay()

        try:
            results_raw = list(
                self.ddgs.text(
                    query=full_query,
                    region=REGIONS.get(search_data.region, search_data.region),
                    safesearch="moderate",
                    max_results=limit,
                    backend=search_data.backend,
                )
            )

            results = []
            for r in results_raw:
                try:
                    results.append(
                        {
                            "title": r.get("title", ""),
                            "url": r.get("href", ""),
                            "snippet": r.get("body", ""),
                            "source": "duckduckgo",
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed DDG result: {e}")
                    continue

            # Save to cache with RAW query
            self._cache_save(
                search_data.query, {"results": results, "query": full_query}, user_id=search_data.user_id, **cache_params
            )
            logger.info(f"[API] DuckDuckGo: {len(results)} results for: '{search_data.query}'")
            return results

        except Exception as e:
            logger.error(f"DuckDuckGo API search failed: {e}")
            raise ScraperException(f"DuckDuckGo API search failed: {e}") from e

    def search_with_operators(
        self, search_data: SearchData, operators: DuckDuckGoOperators | None = None
    ) -> list[dict[str, Any]]:
        """
        Search with advanced DuckDuckGo operators.

        Args:
            search_data: SearchData(
                query: Base search query
                category: Category for boosting
                max_results: Max results
                region: Region code
                backend: Search backend
                user_id: Whether to store a perticular request to the affiliated user.
            )
            operators: DuckDuckGoOperators instance with operators applied

        Returns:
            List of dictionaries with web search results: title, url, snippet, source.

        Example:
            >>> ops = DuckDuckGoOperators("privacy").filetype("pdf").site("eff.org")
            >>> results = api.search_with_operators(SearchData("privacy"), operators=ops)
        """
        final_query = operators.build() if operators else search_data.query

        return self.search(
            SearchData(
                query=final_query,
                max_results=search_data.max_results,
                category=search_data.category,
                region=search_data.region,
                backend=search_data.backend,
                user_id=search_data.user_id
            )
        )

    def search_images(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Search for images

        Args:
            search_data: SearchData(
                query: Base search query
                category: Category for boosting
                max_results: Max results
                region: Region code
                backend: Search backend
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with images search results

        Example:
            >>> search_data = SearchData(query="Jennie Kim Wallpapers", category="images", max_results=10)
            >>> results = api.search_images(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if not self.ddgs:
            raise ScraperException("DuckDuckGo API not available")

        # Cache parameters
        cache_params = {
            "kind": "images",
            "max_results": search_data.max_results,
            "region": search_data.region,
            "backend": search_data.backend,
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] DuckDuckGo Images: '{search_data.query}'")
                return cached.get("results", [])

        self._random_delay()

        try:
            imgs = list(
                self.ddgs.images(
                    query=search_data.query,
                    region=REGIONS.get(search_data.region, search_data.region),
                    max_results=search_data.max_results,
                    backend=search_data.backend,
                )
            )

            results = []
            for i in imgs:
                try:
                    results.append(
                        {
                            "title": i.get("title", ""),
                            "url": i.get("image", ""),
                            "thumbnail": i.get("thumbnail", ""),
                            "source": i.get("source", ""),
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed image result: {e}")
                    continue

            # Save with RAW query
            self._cache_save(search_data.query, {"results": results}, user_id=search_data.user_id, **cache_params)
            logger.info(
                f"[API] DuckDuckGo Images: {len(results)} results for: '{search_data.query}'"
            )
            return results

        except Exception as e:
            logger.error(f"DDG Images failed: {e}")
            raise ScraperException(f"DuckDuckGo images search failed: {e}") from e

    def search_videos(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Search for videos

        Args:
            search_data: SearchData(
                query: Base search query
                category: Category for boosting
                max_results: Max results
                region: Region code
                backend: Search backend
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with videos search results

        Example:
            >>> search_data = SearchData(query="Python Programming", max_results=10)
            >>> results = api.search_videos(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if not self.ddgs:
            raise ScraperException("DuckDuckGo API not available")

        # Cache parameters
        cache_params = {
            "kind": "videos",
            "max_results": search_data.max_results,
            "region": search_data.region,
            "backend": search_data.backend,
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] DuckDuckGo Videos: '{search_data.query}'")
                return cached.get("results", [])

        self._random_delay()

        try:
            vids = list(
                self.ddgs.videos(
                    query=search_data.query,
                    region=REGIONS.get(search_data.region, search_data.region),
                    max_results=search_data.max_results,
                    backend=search_data.backend,
                )
            )
            results = []

            for v in vids:
                try:
                    thumbnail = ""
                    images = v.get("images")
                    if isinstance(images, dict):
                        thumbnail = images.get("medium", "")

                    results.append(
                        {
                            "title": v.get("title", ""),
                            "url": v.get("content", ""),
                            "duration": v.get("duration", ""),
                            "thumbnail": thumbnail,
                            "publisher": v.get("publisher", ""),
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed video result: {e}")
                    continue

            # Save with RAW query
            self._cache_save(search_data.query, {"results": results}, user_id=search_data.user_id, **cache_params)
            logger.info(
                f"[API] DuckDuckGo Videos: {len(results)} results for: '{search_data.query}'"
            )
            return results

        except Exception as e:
            logger.error(f"DDG Videos failed: {e}")
            raise ScraperException(f"DuckDuckGo videos search failed: {e}") from e

    def search_news(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Search for news articles

        Args:
            search_data: SearchData(
                query: Base search query
                category: Category for boosting
                max_results: Max results
                region: Region code
                backend: Search backend
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with news search results

        Example:
            >>> search_data = SearchData(query="Python Programming", max_results=10)
            >>> results = api.search_news(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if not self.ddgs:
            raise ScraperException("DuckDuckGo API not available")

        # Cache parameters
        cache_params = {
            "kind": "news",
            "max_results": search_data.max_results,
            "region": search_data.region,
            "backend": search_data.backend,
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] DuckDuckGo News: '{search_data.query}'")
                return cached.get("results", [])

        self._random_delay()

        try:
            news = list(
                self.ddgs.news(
                    query=search_data.query,
                    region=REGIONS.get(search_data.region, search_data.region),
                    max_results=search_data.max_results,
                    backend=search_data.backend,
                )
            )
            results = []
            for n in news:
                try:
                    results.append(
                        {
                            "title": n.get("title", ""),
                            "url": n.get("url", ""),
                            "snippet": n.get("body", ""),
                            "date": n.get("date", ""),
                            "source": n.get("source", ""),
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed news result: {e}")
                    continue

            # Save with RAW query
            self._cache_save(search_data.query, {"results": results}, user_id=search_data.user_id, **cache_params)
            logger.info(f"[API] DuckDuckGo News: {len(results)} results for: '{search_data.query}'")
            return results

        except Exception as e:
            logger.error(f"DDG News failed: {e}")
            raise ScraperException(f"DuckDuckGo news search failed: {e}") from e

    def search_books(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Search for books using ddgs 9.x books() method.

        Args:
            search_data: SearchData(
                query: Book search query (title, author, ISBN, etc.)
                page: Page number for pagination
                backend: Search backend (auto, google, etc.)
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with books search results

        Example:
            >>> search_data = SearchData(query="Python Programming", max_results=10, page=1, backend="auto")
            >>> results = api.search_books(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if not self.ddgs:
            raise ScraperException("DuckDuckGo API not available")

        limit = max(1, min(search_data.max_results, 10))
        # Cache parameters
        cache_params = {
            "kind": "books",
            "max_results": limit,
            "region": None,
            "backend": search_data.backend,
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] DuckDuckGo Books: '{search_data.query}'")
                return cached.get("results", [])

        self._random_delay()

        try:
            books = list(
                self.ddgs.books(
                    query=search_data.query,
                    max_results=search_data.max_results,
                    page=search_data.page,
                    backend=search_data.backend,
                )
            )

            results = []
            for b in books:
                try:
                    results.append(
                        {
                            "title": b.get("title", ""),
                            "author": b.get("author", ""),
                            "publisher": b.get("publisher", ""),
                            "year": b.get("year", ""),
                            "isbn": b.get("isbn", ""),
                            "url": b.get("url", ""),
                            "info": b.get("info", ""),
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed book result: {e}")
                    continue

            # Save with RAW query
            self._cache_save(search_data.query, {"results": results}, user_id=search_data.user_id, **cache_params)
            logger.info(
                f"[API] DuckDuckGo Books: {len(results)} results for: '{search_data.query}'"
            )
            return results

        except Exception as e:
            logger.error(f"DDG Books search failed: {e}")
            raise ScraperException(f"DuckDuckGo books search failed: {e}") from e

    def get_infobox(self, url: str) -> dict[str, Any] | None:
        """
        Fetch basic metadata for a result URL using the WebScraper cache.
        """
        if not url or not isinstance(url, str):
            return None

        scraper = WebScraper(self.config)

        try:
            # Crawl a single page and get the cached record
            crawl_generator = scraper.scrape(url)
            if not crawl_generator:
                return None
            link = crawl_generator.get('url')

            page_data = None
            if isinstance(link, str):
                page_data = manager.get_scraped_page(link)

            if not page_data:
                return None

            # FIXED: WebScraper stores this as "plain_text", not "plaintext"
            return {
                "title": page_data.get("title", ""),
                "description": page_data.get("plain_text", "")[:500],
                "url": url,
            }
        except ValueError as e:
            logger.warning(f"Invalid URL for infobox {url}: {e}")
            return None
        except Exception as e:
            logger.warning(f"Failed to get infobox for {url}: {e}")
            return None

    def search_enriched(
        self,
        search_data: SearchData,
        include_infobox: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Search with enriched metadata from page crawls

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                region: Region code (us-en, uk-en, etc.).
                backend: Search engine backend (duckduckgo, google, brave, etc.).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results: title, url, snippet, source.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_images(search_data)
        """
        try:
            results = self.search(
                SearchData(
                    search_data.query,
                    category=search_data.category,
                    max_results=search_data.max_results,
                    user_id=search_data.user_id
                )
            )
        except (ScraperException, ValueError) as e:
            logger.error(f"DDG search_enriched failed: {e}")
            return []

        enriched = []
        for r in results:
            item = {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("snippet", ""),
            }

            if include_infobox and r.get("url"):
                try:
                    item["infobox"] = self.get_infobox(r["url"])
                except Exception as e:
                    logger.debug(f"Failed to get infobox: {e}")

            enriched.append(item)

        return enriched

    def search_and_crawl(
        self,
        search_data: SearchData,
        scraper: WebScraper | None = None,
        max_crawl: int = 5,
    ) -> list[str]:
        """
        Search and crawl top results

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                region: Region code (us-en, uk-en, etc.).
                backend: Search engine backend (duckduckgo, google, brave, etc.).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results: title, url, snippet, source.

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the DuckDuckGo API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_images(search_data)
        """
        if scraper is None:
            scraper = WebScraper(self.config)

        try:
            results = self.search(
                SearchData(
                    search_data.query,
                    category=search_data.category,
                    max_results=search_data.max_results or 10,
                    backend=search_data.backend or "duckduckgo",
                    user_id=search_data.user_id
                )
            )
        except ScraperException as e:
            logger.error(f"DuckDuckGo search_and_crawl failed: {e}")
            return []

        urls = [r["url"] for r in results[:max_crawl] if r.get("url")]
        crawled: list[str] = []

        for url in urls:
            try:
                crawl_generator = scraper.scrape(url)
                if not crawl_generator:
                    break
                link = crawl_generator.get('url')

                if isinstance(link, str):
                    crawled.append(link)
            except ValueError as e:
                logger.warning(f"Invalid URL for crawling {url}: {e}")
            except Exception as e:
                logger.warning(f"Crawl failed {url}: {e}")

        logger.info(f"Successfully crawled {len(crawled)}/{len(urls)} DDG URLs")
        return crawled


# Fallback: Pure HTTP scraping (rarely needed)
class DuckDuckGoScraperFallback(_DuckDuckGoBase):
    """Fallback if ddgs ever breaks (keeps interface parity)"""

    def search(self, *args, **kwargs):
        logger.warning("DuckDuckGo fallback scraper activated (not implemented)")
        return []

    def search_with_operators(self, *args, **kwargs):
        logger.warning("DuckDuckGo fallback scraper activated (not implemented)")
        return []


# Unified Facade – Use this in your code
class DuckDuckGoSearch:
    """
    Smart wrapper: Always tries fast ddgs API first.
    Matches GoogleScraper interface exactly.
    """

    def __init__(self, config: SettingsConfig | None = None):
        self.config = config or SettingsConfig()
        self.api = DuckDuckGoAPI(self.config)
        self.fallback = DuckDuckGoScraperFallback(self.config)
        logger.info("DuckDuckGoSearch: Using ddgs backend (fast + privacy-friendly)")

    def __getattr__(self, name):
        """Delegate all method calls to API instance"""
        return getattr(self.api, name)
