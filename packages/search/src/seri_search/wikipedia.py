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
from seri_scraper.core import WebScraper
from seri_scraper.robots import can_fetch
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _HTTP_429_TOO_MANY_REQUEST_ERROR,
    _HTTP_503_SERVICE_UNAVAILABLE_ERROR,
    _HTTP_504_GATEWAY_TIMEOUT_ERROR,
    _MAX_RESULT_LIMIT,
    _MAX_SENTENCE_LIMIT,
)
from seri_utils.error import (
    APIQuotaExceeded,
    DatabaseError,
    NetworkError,
    ParsingError,
    ScraperException,
)
from seri_utils.models import SearchData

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

DISAMBIGUATION_HINTS = {
    # Music
    "singer", "rapper", "musician", "artist", "band", "vocalist",
    "songwriter", "producer", "dj", "composer",
    # Acting / Film
    "actor", "actress", "director", "filmmaker", "screenwriter",
    # Sports
    "footballer", "basketball player", "tennis player", "athlete",
    "boxer", "swimmer", "sprinter", "cricketer",
    # Tech / Science
    "programming language", "software", "framework", "scientist",
    "physicist", "mathematician", "engineer", "inventor",
    # Politics
    "politician", "president", "prime minister", "senator", "minister",
    # Other
    "youtuber", "streamer", "model", "author", "poet", "philosopher",
    "painter", "architect", "businessman", "entrepreneur",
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

    def __init__(self, config: SettingsConfig | None = None) -> None:
        """
        Initialize Wikipedia API client.

        Args:
            config: SettingsConfig instance
        """
        self.config = config or SettingsConfig()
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
            logger.warning("Wikipedia blocked by robots.txt – proceeding (API calls are allowed)")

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
            self.db.save_request("wikipedia", query, json.dumps(data), user_id=user_id, **kwargs)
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
            clean_text = re.sub(r"\s+", " ", clean_text)
            return clean_text.strip()
        except Exception:
            # Fallback: basic regex stripping
            clean = re.sub(r"<[^>]+>", "", html_text)
            clean = re.sub(r"\s+", " ", clean)
            return clean.strip()

    def _build_search_query(self, category: str, query: str) -> str:
        """Build search query with category prefix"""
        prefix = CATEGORY_PREFIXES.get(category.lower(), "")
        if prefix and query:
            return f"{prefix} {query}"
        if prefix:
            return prefix
        return query

    def _get_page_key(self, title: str | None, pageid: int | None, type: str) -> str:
        """
        Generate a cache query key from title or pageid.

        Args:
            title: Page title
            pageid: Page ID
            type: which method used

        Returns:
            str: 'title:Title_type:Type' or 'pageid:12345_type:Type'

        Raises:
            ValueError: If neither title nor pageid is provided
        """
        if title:
            return f"title:{title}_type:{type}"
        elif pageid is not None:
            return f"pageid:{pageid}_type:{type}"
        raise ValueError("Either title or pageid must be provided")

    def _make_api_request(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Make a request to the Wikipedia API and handle common errors.

        Args:
            params: API parameters

        Returns:
            dict: JSON response data

        Raises:
            APIQuotaExceeded: If rate limited
            ScraperException: For API errors
            NetworkError: For HTTP errors
            ParsingError: For JSON errors
        """
        resp: requests.Response | None = None
        try:
            resp = self.session.get(WIKIPEDIA_API, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            if "error" in data:
                error_info = data["error"]
                error_code = error_info.get("code", "unknown")
                error_msg = error_info.get("info", "Unknown error")

                if error_code in ("maxlag", "ratelimited"):
                    raise APIQuotaExceeded(f"Wikipedia API rate limited: {error_msg}")
                else:
                    raise ScraperException(f"Wikipedia API error ({error_code}): {error_msg}")

            return data

        except APIQuotaExceeded:
            raise

        except requests.exceptions.HTTPError as e:
            status = resp.status_code if resp is not None else None
            if status == _HTTP_429_TOO_MANY_REQUEST_ERROR:
                logger.error(f"Wikipedia API rate limit exceeded: {e}")
                raise APIQuotaExceeded("Wikipedia API rate limit exceeded") from e
            elif status in (_HTTP_503_SERVICE_UNAVAILABLE_ERROR, _HTTP_504_GATEWAY_TIMEOUT_ERROR):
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
            logger.error(f"Wikipedia API error: {e}")
            raise ScraperException(f"Wikipedia API error: {e}") from e

    def search(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Search Wikipedia with optional category boosting.

        Args:
            search_data: SearchData(
                query: Search terms (non-empty string).
                category: One of: books, entertainment, games, history, other.
                max_results: Max results to return (1-50, default 10).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dicts with keys: title, url, snippet, pageid, category.

        Raises:
            ValueError: If query is empty or limit is outside 1-50.
            ScraperException: If the Wikipedia API request or parsing fails.
            APIQuotaExceeded: If the API rate limit or quota is exceeded.

        Example:
            >>> wiki = WikipediaScraper()
            >>> results = wiki.search(SearchData("Python programming", category="other", max_results=10))
            >>> print(f"Found {len(results)} results")
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if (
            not isinstance(search_data.max_results, int)
            or search_data.max_results <= 0
            or search_data.max_results > _MAX_RESULT_LIMIT
        ):
            raise ValueError("Max Results must be an integer between 1 and 50")

        category = search_data.category.lower()
        if category not in CATEGORY_PREFIXES:
            logger.warning(f"Unknown category: {category}. Using 'other'.")
            category = "other"

        # Build full query with category prefix (for API search)
        search_query = self._build_search_query(category, search_data.query)

        # Cache parameters (SQLiteManager handles key generation)
        cache_params = {
            "kind": "search",
            "category": category,
            "max_results": search_data.max_results,
        }

        # Check cache with RAW query (not search_query with prefix)
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia: '{search_data.query}'")
                return cached.get("results", [])

        # Build API request parameters
        params = {
            "action": "query",
            "list": "search",
            "srsearch": search_query,
            "srlimit": min(search_data.max_results, 50),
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
                self._cache_save(
                    search_data.query, {"results": [], "query": search_query}, **cache_params
                )
                return []

            for item in search_results[: search_data.max_results]:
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
            self._cache_save(
                search_data.query, {"results": results, "query": search_query}, user_id=search_data.user_id, **cache_params
            )
            logger.info(
                f"Wikipedia [{category}] found {len(results)} results for: '{search_data.query}'"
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

    def get_summary(
        self,
        title: str | None = None,
        pageid: int | None = None,
        sentences: int = 5,
        user_id: int | None = None
    ) -> str:
        """
        Get a plain text summary (introduction) of a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)
            sentences: Number of sentences in the summary (1-10, default 5)
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            str: Plain text summary

        Raises:
            ValueError: If neither title nor pageid provided, or invalid sentences
            ScraperException: If API request or parsing fails
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> summary = wiki.get_summary(title="Python (programming language)")
            >>> print(summary)
        """
        if sentences < 1 or sentences > _MAX_SENTENCE_LIMIT:
            raise ValueError("sentences must be between 1 and 10")

        query_key = self._get_page_key(title, pageid, type="summary")

        cache_params = {
            "kind": "summary",
            "sentences": sentences,
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia summary: '{query_key}'")
                return cached.get("summary", "")

        params = {
            "action": "query",
            "prop": "extracts",
            "exintro": True,
            "explaintext": True,
            "exsentences": sentences,
            "format": "json",
        }

        if title:
            params["titles"] = title
        else:
            params["pageids"] = pageid

        try:
            data = self._make_api_request(params)

            pages = data.get("query", {}).get("pages", {})
            if not pages:
                raise ScraperException("No page found in response")

            # Get the first (and only) page
            page = next(iter(pages.values()))
            summary = page.get("extract", "").strip()

            if not summary:
                logger.info(f"No summary available for: {query_key}")
                summary = ""

            self._cache_save(query_key, {"summary": summary}, user_id=user_id, **cache_params)
            logger.info(f"Wikipedia summary fetched for: '{query_key}'")
            return summary

        except Exception:
            raise

    def get_article(
        self,
        title: str | None = None,
        pageid: int | None = None,
        user_id: int | None = None,
    ) -> str:
        """
        Get the full plain text content of a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            str: Full plain text article content

        Raises:
            ValueError: If neither title nor pageid provided
            ScraperException: If API request or parsing fails
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> article = wiki.get_article(title="Python (programming language)")
            >>> print(article[:100])
        """
        query_key = self._get_page_key(title, pageid, type="article")

        cache_params = {
            "kind": "article",
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia article: '{query_key}'")
                return cached.get("article", "")

        params = {
            "action": "query",
            "prop": "extracts",
            "explaintext": True,
            "format": "json",
        }

        if title:
            params["titles"] = title
        else:
            params["pageids"] = pageid

        try:
            data = self._make_api_request(params)

            pages = data.get("query", {}).get("pages", {})
            if not pages:
                raise ScraperException("No page found in response")

            # Get the first (and only) page
            page = next(iter(pages.values()))
            article = page.get("extract", "").strip()

            if not article:
                logger.info(f"No article content available for: {query_key}")
                article = ""

            self._cache_save(query_key, {"article": article}, user_id=user_id, **cache_params)
            logger.info(f"Wikipedia article fetched for: '{query_key}'")
            return article

        except Exception:
            raise

    def get_categories(
        self,
        title: str | None = None,
        pageid: int | None = None,
        limit: int = 50,
        user_id: int | None = None
    ) -> list[str]:
        """
        Get the list of categories for a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)
            limit: Max categories to return (default 50)
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            List[str]: Category names (without 'Category:' prefix)

        Raises:
            ValueError: If neither title nor pageid provided, or invalid limit
            ScraperException: If API request or parsing fails
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> categories = wiki.get_categories(title="Python (programming language)")
            >>> print(categories)
        """
        if limit < 1:
            raise ValueError("limit must be at least 1")

        query_key = self._get_page_key(title, pageid, type="categories")

        cache_params = {
            "kind": "categories",
            "limit": limit,
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia categories: '{query_key}'")
                return cached.get("categories", [])

        params = {
            "action": "query",
            "prop": "categories",
            "cllimit": min(limit, 500),  # API max is 500
            "format": "json",
        }

        if title:
            params["titles"] = title
        else:
            params["pageids"] = pageid

        try:
            data = self._make_api_request(params)

            pages = data.get("query", {}).get("pages", {})
            if not pages:
                raise ScraperException("No page found in response")

            # Get the first (and only) page
            page = next(iter(pages.values()))
            raw_categories = page.get("categories", [])

            categories = []
            for cat in raw_categories:
                cat_title = cat.get("title", "")
                if cat_title.startswith("Category:"):
                    categories.append(cat_title[9:].strip())

            if not categories:
                logger.info(f"No categories found for: {query_key}")

            self._cache_save(query_key, {"categories": categories}, user_id=user_id, **cache_params)
            logger.info(f"Wikipedia categories fetched for: '{query_key}' ({len(categories)})")
            return categories

        except Exception:
            raise

    def get_sections_list(
            self,
            title: str | None = None,
            pageid: int | None = None,
            user_id: int | None = None,
        ) -> list[dict[str, Any]]:
            """
            Get the list of sections in a Wikipedia article.

            Args:
                title: Page title (e.g., "Python (programming language)")
                pageid: Page ID (e.g., 23862)
                user_id: Whether to store a perticular request to the affiliated user.

            Returns:
                List[dict]: Sections with keys: index, level, title, etc.

            Raises:
                ValueError: If neither title nor pageid provided
                ScraperException: If API request or parsing fails
                APIQuotaExceeded: If rate limited

            Example:
                >>> wiki = WikipediaSearch()
                >>> sections = wiki.get_sections_list(title="Python (programming language)")
                >>> print(sections[0]["title"])
            """
            query_key = self._get_page_key(title, pageid, type="section_list")

            cache_params = {
                "kind": "sections_list",
            }

            if self._is_cache_valid(query_key, **cache_params):
                cached = self._cache_get(query_key, **cache_params)
                if cached:
                    logger.info(f"[CACHE] Wikipedia sections list: '{query_key}'")
                    return cached.get("sections", [])

            params: dict[str, Any] = {
                "action": "query",
                "prop": "sections",
                "format": "json",
            }

            if title:
                params["titles"] = title
            if pageid:
                params["pageids"] = pageid

            try:
                data = self._make_api_request(params)

                pages = data.get("query", {}).get("pages", {})
                if not pages:
                    raise ScraperException("No page found in response")

                # Get the first (and only) page
                page = next(iter(pages.values()))
                sections = page.get("sections", [])

                if not sections:
                    logger.info(f"No sections found for: {query_key}")

                self._cache_save(query_key, {"sections": sections}, user_id=user_id, **cache_params)
                logger.info(f"Wikipedia sections list fetched for: '{query_key}' ({len(sections)})")
                return sections

            except Exception:
                raise

    def get_section(
        self,
        title: str | None = None,
        pageid: int | None = None,
        section_title: str | None = None,
        section_index: int | None = None,
        user_id: int | None = None,
    ) -> str:
        """
        Get the plain text content of a specific section in a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)
            section_title: Section title (e.g., "History") - will lookup index if provided
            section_index: Section index (e.g., 1) - use this or section_title
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            str: Plain text section content

        Raises:
            ValueError: If neither title/pageid nor section_title/index provided
            ScraperException: If API request, parsing, or section not found
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> section = wiki.get_section(title="Python (programming language)", section_title="History")
            >>> print(section[:100])
        """
        if section_title is None and section_index is None:
            raise ValueError("Either section_title or section_index must be provided")

        query_key = self._get_page_key(title, pageid, type="section")

        cache_params = {
            "kind": "section",
            "section_title": section_title,
            "section_index": section_index,
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia section: '{query_key}'")
                return cached.get("section", "")

        # If section_title provided, find index
        if section_title is not None:
            sections = self.get_sections_list(title=title, pageid=pageid)
            found_index = None
            for sec in sections:
                if sec.get("line") == section_title or sec.get("title") == section_title:
                    found_index = int(sec.get("index", -1))
                    break
            if found_index is None:
                raise ScraperException(f"Section '{section_title}' not found in '{query_key}'")
            section_index = found_index

        # Now fetch the section HTML
        params = {
            "action": "parse",
            "prop": "text",
            "section": section_index,
            "format": "json",
        }

        if title:
            params["page"] = title
        else:
            params["pageid"] = pageid

        try:
            data = self._make_api_request(params)

            parse_data = data.get("parse", {})
            if not parse_data:
                raise ScraperException("No parse data in response")

            html = parse_data.get("text", {}).get("*", "")
            if not html:
                logger.info(f"No content in section {section_index} for: {query_key}")
                return ""

            # Strip HTML to plain text
            soup = BeautifulSoup(html, "html.parser")
            plain_text = soup.get_text(separator="\n", strip=True)

            self._cache_save(query_key, {"section": plain_text}, user_id=user_id, **cache_params)
            logger.info(f"Wikipedia section fetched for: '{query_key}' (index {section_index})")
            return plain_text

        except Exception:
            raise

    def get_infobox(
        self,
        title: str | None = None,
        pageid: int | None = None,
        user_id: int | None = None
    ) -> dict[str, str]:
        """
        Extract the infobox as a dictionary from a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            dict[str, str]: Infobox key-value pairs

        Raises:
            ValueError: If neither title nor pageid provided
            ScraperException: If API request, parsing, or no infobox found
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> infobox = wiki.get_infobox(title="Albert Einstein")
            >>> print(infobox.get("Born"))
        """
        if title:
            title = title.replace(' ', '_')
        query_key = self._get_page_key(title, pageid, type="infobox")

        cache_params = {
            "kind": "infobox",
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia infobox: '{query_key}'")
                return cached.get("infobox", {})

        # Fetch the lead section HTML (infobox is usually there)
        params = {
            "action": "parse",
            "prop": "text",
            "section": 0,
            "format": "json",
        }

        if title:
            params["page"] = title
        else:
            params["pageid"] = pageid

        try:
            data = self._make_api_request(params)

            parse_data = data.get("parse", {})
            if not parse_data:
                raise ScraperException("No parse data in response")

            html = parse_data.get("text", {}).get("*", "")
            if not html:
                logger.info(f"No lead section content for: {query_key}")
                return {}

            soup = BeautifulSoup(html, "lxml")
            infobox = soup.find("table", class_="infobox")

            if not infobox:
                logger.info(f"No infobox found for: {query_key}")
                return {}

            data_dict = {}
            for tr in infobox.find_all("tr"):
                th = tr.find("th")
                td = tr.find("td")
                if th and td:
                    key = th.get_text(strip=True).replace("\n", " ").lower().replace("\xa0", " ").replace(" ", "_")
                    value = td.get_text(strip=True, separator=" ").replace("\n", " ").replace("\xa0", " ")
                    if key == "website":
                        alink = td.find("a")
                        if alink and (href := alink.get("href")) and isinstance(href, str):
                            href = href.strip()
                            if href and href.startswith("//"):
                                value = "https:" + href
                            elif href and not href.startswith(("http://", "https://")):
                                value = "https://" + href.lstrip("/")
                            else:
                                value = href
                    if key == "awards":
                        alink = td.find('a')
                        if alink and (href := alink.get("href")) and isinstance(href, str):
                            href = href.strip()
                            if href and href.startswith('/wiki'):
                                value = "https://en.wikipedia.org" + href
                            else:
                                value = href
                    if key == "works":
                        alink = td.find('a')
                        if alink and (href := alink.get("href")) and isinstance(href, str):
                            href = href.strip()
                            if href and href.startswith('/wiki'):
                                value = "https://en.wikipedia.org" + href
                            else:
                                value = href
                    data_dict[key] = value

            img_cell = infobox.find("td", class_="infobox-image")
            if img_cell:
                img_tag = img_cell.find("img")
                if img_tag is not None:
                    src = img_tag.get("src")
                    if isinstance(src, str) and src is not None:
                        if src.startswith("//"):
                            data_dict["image_url"] = "https:" + src
                        elif src.startswith(("http://", "https://")):
                            data_dict["image_url"] = src
                    else:
                        data_dict["image_url"] = None
                else:
                    data_dict["image_url"] = None
            # add official link for wikipedia
            data_dict["source_url"] = f"https://en.wikipedia.org/wiki/{title or pageid}"
            self._cache_save(query_key, {"infobox": data_dict}, user_id=user_id, **cache_params)
            logger.info(f"Wikipedia infobox fetched for: '{query_key}' ({len(data_dict)} fields)")
            return data_dict

        except Exception:
            raise

    def get_infobox_with_summary(
        self,
        title: str | None = None,
        pageid: int | None = None,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """
        Extract the infobox as a dictionary and a short plain-text summary (lead section)
        from a Wikipedia article.

        Args:
            title: Page title (e.g., "Python (programming language)")
            pageid: Page ID (e.g., 23862)

        Returns:
            dict[str, Any]: {
                "infobox": dict[str, str],     # key-value pairs from infobox
                "summary": str                 # plain text lead section summary
            }
            Empty values if nothing was found.

        Raises:
            ValueError: If neither title nor pageid provided
            ScraperException: If API request or parsing fails
            APIQuotaExceeded: If rate limited

        Example:
            >>> wiki = WikipediaSearch()
            >>> result = wiki.get_infobox(title="Albert Einstein")
            >>> print(result["infobox"].get("Born"))
            >>> print(result["summary"][:150] + "...")
        """
        if not title and pageid is None:
            raise ValueError("Either title or pageid must be provided")
        raw_title = title
        if title:
            title = title.replace(' ', '_')
        query_key = self._get_page_key(title, pageid, type="infobox_with_summary")
        cache_params = {
            "kind": "infobox_with_summary",  # ← changed kind so it doesn't collide with old cache
        }

        if self._is_cache_valid(query_key, **cache_params):
            cached = self._cache_get(query_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikipedia infobox + summary: '{query_key}'")
                return cached.get("data", {"infobox": {}, "summary": ""})

        # API parameters — fetch BOTH parsed HTML (for infobox) and plain-text extract
        params = {
            "action": "query",
            "prop": "extracts",  # extracts = summary, pageimages optional bonus
            "exintro": True,                # only lead section
            "explaintext": True,            # plain text, no wiki markup
            "exsentences": 5,               # ≈ first 4–6 sentences (adjust 3–10 as needed)
            "format": "json",
            # "redirects": 1,                 # follow redirects
        }

        if title:
            params["titles"] = title
        else:
            params["pageids"] = pageid

        try:
            data = self._make_api_request(params)

            pages = data.get("query", {}).get("pages", {})
            if not pages:
                raise ScraperException("No page found in response")

            page = next(iter(pages.values()))

            # Handle missing / invalid page
            if "missing" in page or "invalid" in page:
                logger.info(f"Page not found for: {query_key}")
                result = {"infobox": {}, "summary": ""}
                # self._cache_save(query_key, {"data": result}, **cache_params)
                return result

            # 1. Plain-text summary from TextExtracts
            summary = page.get("extract", "").strip()

            infobox_dict = self.get_infobox(title=raw_title, pageid=page.get('pageid'))
            result = {
                "infobox": infobox_dict,
                "summary": summary or ""   # fallback if extract missing
            }

            self._cache_save(query_key, {"data": result}, user_id=user_id, **cache_params)
            logger.info(
                f"Wikipedia infobox + summary fetched for: '{query_key}' "
                f"({len(infobox_dict)} infobox fields, {len(summary)} chars summary)"
            )

            return result

        except APIQuotaExceeded:
            raise
        except Exception as e:
            logger.error(f"Error fetching infobox + summary for {query_key}: {e}")
            raise ScraperException(f"Failed to fetch infobox + summary: {e}") from e

    def resolve_wikipedia_title(
        self,
        query: str,
        user_id: int | None = None,
    ) -> str:
        """
        Resolves a loose user query to the best matching Wikipedia canonical title.

        Strategy:
            1. If missing/ambiguous, use Wikipedia opensearch to find candidates
            2. Pick the best candidate using disambiguation keyword matching
            3. Fallback: return the original query as-is

        Args:
            query: Raw user query e.g. "python programming", "brad pitt", "beatles"

        Returns:
            Best matching Wikipedia page title e.g. "Python_(programming_language)"
        """
        cache_key = f"title_resolve:{query.lower().strip()}"
        if self._is_cache_valid(cache_key, kind="title_resolve"):
            cached = self._cache_get(cache_key, kind="title_resolve")
            if cached:
                return cached.get("data", query)

        candidates = self._opensearch(query, limit=5)

        if not candidates:
            # opensearch found nothing — return raw query and let caller handle 404
            return query

        q_lower = query.lower()
        hints_in_query = [h for h in DISAMBIGUATION_HINTS if h in q_lower]

        best = self._pick_best_candidate(candidates, hints_in_query, query)

        self._cache_save(cache_key, {"data": best}, user_id=user_id, kind="title_resolve")
        logger.info(f"Resolved '{query}' → '{best}'")
        return best

    def _opensearch(self, query: str, limit: int = 5) -> list[str]:
        """
        Uses Wikipedia's opensearch API to get ranked title suggestions.
        Returns list of title strings.
        """
        try:
            params = {
                "action": "opensearch",
                "search": query,
                "limit": limit,
                "namespace": 0,
                "format": "json",
            }
            resp = self.session.get(WIKIPEDIA_API, params=params, timeout=10)
            resp.raise_for_status()
            data: list[Any] = resp.json()
            # opensearch returns [query, [titles], [descriptions], [urls]]
            if isinstance(data, list) and len(data) > 1:
                titles = data[1]
                return titles if isinstance(titles, list) else []
            return []
        except Exception as e:
            logger.warning(f"Opensearch failed for '{query}': {e}")
            return []


    def _pick_best_candidate(
        self,
        candidates: list[str],
        hints: list[str],
        original_query: str,
    ) -> str:
        """
        Scores each candidate title against disambiguation hints from the query.

        Scoring:
            +3  hint appears in candidate title (e.g. "singer" in "Jennie_(singer)")
            +2  candidate title starts with query words (strong name match)
            +1  query words appear anywhere in candidate
            -1  candidate contains unrelated disambiguation terms
        """
        UNRELATED_TERMS = {"disambiguation", "list of", "discography", "filmography"}
        q_words = set(original_query.lower().split())

        best_title = candidates[0]  # default: first opensearch result
        best_score = -99

        for title in candidates:
            t_lower = title.lower()
            score = 0

            # Penalise clearly unrelated pages
            if any(term in t_lower for term in UNRELATED_TERMS):
                score -= 1

            # Strong signal: hint keyword inside the disambiguation bracket
            # e.g. "singer" in "Jennie_(singer)"
            bracket = re.search(r'\((.+?)\)', title)
            bracket_text = bracket.group(1).lower() if bracket else ""
            for hint in hints:
                if hint in bracket_text:
                    score += 3
                elif hint in t_lower:
                    score += 1

            # Name match: candidate starts with all query words
            if all(w in t_lower for w in q_words):
                score += 2

            if score > best_score:
                best_score = score
                best_title = title

        return best_title

    def search_and_crawl(
        self,
        search_data: SearchData,
        scraper: WebScraper | None = None,
        max_crawl: int = 5,
    ) -> list[str]:
        """
        Search + feed URLs to WebScraper.

        Args:
            search_data: SearchData(
                query: Search terms (non-empty string).
                category: One of: books, entertainment, games, history, other.
                max_results: Max results to return (1-50, default 10).
                user_id: Whether to store a perticular request to the affiliated user.
            )
            scraper: WebScraper instance (creates new one if None)
            max_crawl: Maximum URLs to crawl

        Returns:
            List of successfully crawled URLs
        """
        if scraper is None:
            scraper = WebScraper(self.config)

        try:
            results = self.search(
                SearchData(
                    query=search_data.query,
                    category=search_data.category,
                    max_results=search_data.max_results or 10,
                    user_id=search_data.user_id
                )
            )
        except APIQuotaExceeded as e:
            logger.error(f"Wikipedia API quota exceeded: {e}")
            return []
        except ScraperException as e:
            logger.error(f"Wikipedia search failed: {e}")
            return []

        if not results:
            logger.info(f"No Wikipedia results to crawl for query: {search_data.query}")
            return []

        urls = [r["url"] for r in results[:max_crawl]]
        scraped: list[str] = []

        for url in urls:
            try:
                # scrape() returns a generator, we need to consume it
                crawl_generator = scraper.scrape(url)
                if not crawl_generator:
                    break
                link = crawl_generator.get('url')

                if isinstance(link, str):
                    scraped.append(link)
            except ValueError as e:
                logger.warning(f"Invalid URL for crawling {url}: {e}")
            except Exception as e:
                logger.warning(f"Failed to crawl {url}: {e}")

        logger.info(f"Successfully crawled {len(scraped)}/{len(urls)} Wikipedia URLs")
        return scraped
