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
Robust Wikipedia MediaWiki API wrapper.

Supports category-based search: books, entertainment, games, history, other.
Returns clean, crawl-ready URLs with metadata.
"""

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from seri_db import SQLiteManager
from seri_scraper.config import (
    _HTTP_429_TOO_MANY_REQUEST_ERROR,
    _HTTP_503_SERVICE_UNAVAILABLE_ERROR,
    _HTTP_504_GATEWAY_TIMEOUT_ERROR,
    ScraperConfig,
)
from seri_scraper.core import WebScraper
from seri_scraper.error import (
    APIQuotaExceeded,
    DatabaseError,
    NetworkError,
    ParsingError,
    ScraperException,
)
from seri_scraper.robots import can_fetch

logger = logging.getLogger(__name__)

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

# Category → Search prefix mapping
CATEGORY_PREFIXES: dict[str, str] = {
    "books": "Book:",
    "entertainment": "Category:Entertainment",
    "games": "Category:Video games",
    "history": "Category:History",
    "other": "",
}


class WikipediaSearch:
    """
    Wikipedia API wrapper with category segregation.
    Uses official MediaWiki API.

    Features:
        - Category-based search boosting
        - HTML tag stripping from snippets
        - Automatic caching with TTL
        - Rate limit handling
        - Search and crawl integration
    """

    def __init__(self, config: ScraperConfig | None = None) -> None:
        """
        Initialize Wikipedia API client.

        Args:
            config: ScraperConfig instance
        """
        self.config = config or ScraperConfig()
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": self.config.user_agent,
                "Api-User-Agent": self.config.user_agent,
            }
        )
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}") from e

        self._check_robots()

    def _check_robots(self) -> None:
        if not can_fetch("https://en.wikipedia.org", user_agent=self.config.user_agent):
            logger.warning(
                "Wikipedia blocked by robots.txt – proceeding (API calls are allowed)"
            )

    def _is_cache_valid(self, query: str, **kwargs) -> bool:
        """
        Check if cache is valid for given query.

        Args:
            query: Raw user query (e.g., "Python programming")
            **kwargs: Additional params (kind, category, limit, etc.)
        """
        try:
            cached_data = self.db.get_request("wikipedia", query, **kwargs)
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
            cached_data = self.db.get_request("wikipedia", query, **kwargs)
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception as e:
            logger.debug(f"Cache retrieval error: {e}")
            return None

    def _cache_save(self, query: str, data: dict[str, Any], **kwargs) -> None:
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
            self.db.save_request("wikipedia", query, json.dumps(data), **kwargs)
            logger.debug(f"Cached: {query[:50]}")

        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")

    def _strip_html_tags(self, html_text: str) -> str:
        """
        Strip HTML tags from snippet text.
        Wikipedia API returns snippets with <span class="searchmatch"> tags.
        """
        if not html_text:
            return ""

        try:
            # Use BeautifulSoup for safe HTML stripping
            soup = BeautifulSoup(html_text, "html.parser")
            clean_text = soup.get_text(separator=" ", strip=True)
            # Collapse multiple spaces
            clean_text = re.sub(r'\s+', ' ', clean_text)
            return clean_text.strip()
        except Exception:
            # Fallback: basic regex stripping
            clean = re.sub(r'<[^>]+>', '', html_text)
            clean = re.sub(r'\s+', ' ', clean)
            return clean.strip()

    def _build_search_query(self, category: str, query: str) -> str:
        """Build search query with category prefix"""
        prefix = CATEGORY_PREFIXES.get(category.lower(), "")
        if prefix and query:
            return f"{prefix} {query}"
        if prefix:
            return prefix
        return query

    def search(
        self,
        query: str,
        category: str = "other",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Search Wikipedia with optional category boosting.

        Args:
            query: Search terms (non-empty string).
            category: One of: books, entertainment, games, history, other.
            limit: Max results to return (1-50, default 10).

        Returns:
            List of dicts with keys: title, url, snippet, pageid, category.

        Raises:
            ValueError: If query is empty or limit is outside 1-50.
            ScraperException: If the Wikipedia API request or parsing fails.
            APIQuotaExceeded: If the API rate limit or quota is exceeded.

        Example:
            >>> wiki = WikipediaScraper()
            >>> results = wiki.search("Python programming", category="other", limit=10)
            >>> print(f"Found {len(results)} results")
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        if not isinstance(limit, int) or limit <= 0 or limit > 50:
            raise ValueError("limit must be an integer between 1 and 50")

        category = category.lower()
        if category not in CATEGORY_PREFIXES:
            logger.warning(f"Unknown category: {category}. Using 'other'.")
            category = "other"

        # Build full query with category prefix (for API search)
        search_query = self._build_search_query(category, query)

        # Cache parameters (SQLiteManager handles key generation)
        cache_params = {
            "kind": "search",
            "category": category,
            "limit": limit,
        }

        # Check cache with RAW query (not search_query with prefix)
        if self._is_cache_valid(query, **cache_params):
            cached = self._cache_get(query, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia: '{query}'")
                return cached.get("results", [])

        # Build API request parameters
        params = {
            "action": "query",
            "list": "search",
            "srsearch": search_query,
            "srlimit": min(limit, 50),
            "format": "json",
            "utf8": 1,
            "srprop": "snippet|titlesnippet",
        }

        resp: requests.Response | None = None
        try:
            resp = self.session.get(WIKIPEDIA_API, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            # Check for API errors in response
            if "error" in data:
                error_info = data["error"]
                error_code = error_info.get("code", "unknown")
                error_msg = error_info.get("info", "Unknown error")

                if error_code in ("maxlag", "ratelimited"):
                    raise APIQuotaExceeded(f"Wikipedia API rate limited: {error_msg}")
                else:
                    raise ScraperException(f"Wikipedia API error ({error_code}): {error_msg}")

            results: list[dict[str, Any]] = []
            search_results = data.get("query", {}).get("search", [])

            if not search_results:
                logger.info(f"Wikipedia found no results for: {search_query}")
                # Cache empty results to avoid repeated API calls
                self._cache_save(query, {"results": [], "query": search_query}, **cache_params)
                return []

            for item in search_results[:limit]:
                title = item.get("title", "")
                pageid = item.get("pageid")

                if not title or not pageid:
                    logger.debug(f"Skipping invalid search result: {item}")
                    continue

                url = f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"

                # Strip HTML tags from snippet
                raw_snippet = item.get("snippet", "") or ""
                snippet = self._strip_html_tags(raw_snippet)

                results.append(
                    {
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                        "pageid": pageid,
                        "category": category,
                    }
                )

            # Save to cache with RAW query
            self._cache_save(query, {"results": results, "query": search_query}, **cache_params)
            logger.info(
                f"Wikipedia [{category}] found {len(results)} results for: '{query}'"
            )
            return results

        except APIQuotaExceeded:
            # Re-raise quota errors as-is
            raise

        except requests.exceptions.HTTPError as e:
            status = resp.status_code if resp is not None else None
            if status == _HTTP_429_TOO_MANY_REQUEST_ERROR:
                # Treat HTTP 429 as quota/rate-limit exceeded
                logger.error(f"Wikipedia API rate limit exceeded: {e}")
                raise APIQuotaExceeded("Wikipedia API rate limit exceeded") from e
            elif status in (_HTTP_503_SERVICE_UNAVAILABLE_ERROR, _HTTP_504_GATEWAY_TIMEOUT_ERROR):
                # Service temporarily unavailable
                logger.error(f"Wikipedia API temporarily unavailable ({status}): {e}")
                raise ScraperException(f"Wikipedia API temporarily unavailable ({status})") from e
            else:
                logger.error(f"Wikipedia API HTTP error ({status}): {e}")
                raise NetworkError(f"Wikipedia API HTTP error ({status})") from e

        except requests.exceptions.Timeout as e:
            logger.error(f"Wikipedia API request timeout: {e}")
            raise NetworkError(f"Wikipedia API request timeout: {e}") from e

        except requests.exceptions.RequestException as e:
            logger.error(f"Wikipedia API request failed: {e}")
            raise ScraperException(f"Wikipedia API request failed: {e}") from e

        except json.JSONDecodeError as e:
            logger.error(f"Wikipedia API returned invalid JSON: {e}")
            raise ParsingError(f"Wikipedia API returned invalid JSON: {e}") from e

        except Exception as e:
            logger.error(f"Wikipedia parsing error: {e}")
            raise ScraperException(f"Wikipedia parsing error: {e}") from e

    def search_and_crawl(
        self,
        query: str,
        category: str = "other",
        scraper: WebScraper | None = None,
        max_crawl: int = 5,
    ) -> list[str]:
        """
        Search + feed URLs to WebScraper.

        Args:
            query: Search terms
            category: Category for boosting
            scraper: WebScraper instance (creates new one if None)
            max_crawl: Maximum URLs to crawl

        Returns:
            List of successfully crawled URLs
        """
        if scraper is None:
            scraper = WebScraper(self.config)

        try:
            results = self.search(query, category=category, limit=10)
        except APIQuotaExceeded as e:
            logger.error(f"Wikipedia API quota exceeded: {e}")
            return []
        except ScraperException as e:
            logger.error(f"Wikipedia search failed: {e}")
            return []

        if not results:
            logger.info(f"No Wikipedia results to crawl for query: {query}")
            return []

        urls = [r["url"] for r in results[:max_crawl]]
        scraped: list[str] = []

        for url in urls:
            try:
                # scrape() returns a generator, we need to consume it
                crawl_generator = scraper.scrape(url, max_depth=0, max_pages=1)
                for crawled_url in crawl_generator:
                    scraped.append(crawled_url)
                    break  # Only need first result
            except ValueError as e:
                logger.warning(f"Invalid URL for crawling {url}: {e}")
            except Exception as e:
                logger.warning(f"Failed to crawl {url}: {e}")

        logger.info(f"Successfully crawled {len(scraped)}/{len(urls)} Wikipedia URLs")
        return scraped
