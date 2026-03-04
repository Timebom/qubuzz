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
Google search with API-first + scraping fallback.

Two independent classes:

- GoogleSearchAPI   - official Custom Search JSON API
- GoogleSearchScraper - HTML fallback (BeautifulSoup)
"""

import json
import logging
import random
import re
import time
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from bs4 import BeautifulSoup
from seri_db import SQLiteManager
from seri_scraper.core import WebScraper
from seri_scraper.http_utils import get_with_curl
from seri_scraper.robots import can_fetch
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _HTTP_403_FORBIDDEN_ERROR,
    _HTTP_429_TOO_MANY_REQUEST_ERROR,
    _MAX_RESULT_LIMIT,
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

# Shared constants
GOOGLE_CATEGORIES: dict[str, str] = {
    "books": "books ",
    "entertainment": "entertainment ",
    "games": "games ",
    "history": "history ",
    "other": "",
}

HEADERS_POOL: list[dict[str, str]] = [
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/129.0.0.0 Safari/537.36"
        ),
        "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Safari/605.1.15"
        ),
        "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    },
]

GOOGLE_SEARCH_URL = "https://www.google.com/search"
GOOGLE_API_URL = "https://www.googleapis.com/customsearch/v1"


class GoogleSearchOperators:
    """
    Google Search Operators builder for advanced queries.

    Examples:
        ops = GoogleSearchOperators()
        query = ops.exact_phrase("machine learning").site("arxiv.org").filetype("pdf").build()
        # Result: "machine learning" site:arxiv.org filetype:pdf
    """

    def __init__(self, base_query: str = ""):
        self.parts = [base_query] if base_query else []

    def exact_phrase(self, phrase: str) -> "GoogleSearchOperators":
        """Match exact phrase: "your phrase" """
        self.parts.append(f'"{phrase}"')
        return self

    def exclude(self, term: str) -> "GoogleSearchOperators":
        """Exclude term: -term"""
        self.parts.append(f"-{term}")
        return self

    def or_terms(self, term1: str, term2: str) -> "GoogleSearchOperators":
        """Either term: term1 OR term2"""
        self.parts.append(f"({term1} OR {term2})")
        return self

    def site(self, domain: str) -> "GoogleSearchOperators":
        """Search within site: site:example.com"""
        self.parts.append(f"site:{domain}")
        return self

    def filetype(self, ext: str) -> "GoogleSearchOperators":
        """Search for filetype: filetype:pdf"""
        self.parts.append(f"filetype:{ext}")
        return self

    def intitle(self, text: str) -> "GoogleSearchOperators":
        """Term in title: intitle:text"""
        self.parts.append(f"intitle:{text}")
        return self

    def allintitle(self, text: str) -> "GoogleSearchOperators":
        """All terms in title: allintitle:text"""
        self.parts.append(f"allintitle:{text}")
        return self

    def inurl(self, text: str) -> "GoogleSearchOperators":
        """Term in URL: inurl:text"""
        self.parts.append(f"inurl:{text}")
        return self

    def allinurl(self, text: str) -> "GoogleSearchOperators":
        """All terms in URL: allinurl:text"""
        self.parts.append(f"allinurl:{text}")
        return self

    def intext(self, text: str) -> "GoogleSearchOperators":
        """Term in page text: intext:text"""
        self.parts.append(f"intext:{text}")
        return self

    def allintext(self, text: str) -> "GoogleSearchOperators":
        """All terms in text: allintext:text"""
        self.parts.append(f"allintext:{text}")
        return self

    def related(self, url: str) -> "GoogleSearchOperators":
        """Find related sites: related:example.com"""
        self.parts.append(f"related:{url}")
        return self

    def cache(self, url: str) -> "GoogleSearchOperators":
        """Show cached version: cache:example.com"""
        self.parts.append(f"cache:{url}")
        return self

    def link(self, url: str) -> "GoogleSearchOperators":
        """Find pages linking to URL: link:example.com"""
        self.parts.append(f"link:{url}")
        return self

    def before(self, date: str) -> "GoogleSearchOperators":
        """Results before date: before:YYYY-MM-DD"""
        self.parts.append(f"before:{date}")
        return self

    def after(self, date: str) -> "GoogleSearchOperators":
        """Results after date: after:YYYY-MM-DD"""
        self.parts.append(f"after:{date}")
        return self

    def daterange(self, start: str, end: str) -> "GoogleSearchOperators":
        """Date range: after:start before:end"""
        self.parts.append(f"after:{start} before:{end}")
        return self

    def numrange(self, low: int, high: int) -> "GoogleSearchOperators":
        """Number range: low..high"""
        self.parts.append(f"{low}..{high}")
        return self

    def around(self, num: int, term1: str, term2: str) -> "GoogleSearchOperators":
        """Terms within N words: term1 AROUND(N) term2"""
        self.parts.append(f"{term1} AROUND({num}) {term2}")
        return self

    def define(self, term: str) -> "GoogleSearchOperators":
        """Define term: define:term"""
        self.parts.append(f"define:{term}")
        return self

    def stocks(self, symbol: str) -> "GoogleSearchOperators":
        """Stock info: stocks:AAPL"""
        self.parts.append(f"stocks:{symbol}")
        return self

    def weather(self, location: str) -> "GoogleSearchOperators":
        """Weather info: weather:location"""
        self.parts.append(f"weather:{location}")
        return self

    def movie(self, title: str) -> "GoogleSearchOperators":
        """Movie info: movie:title"""
        self.parts.append(f"movie:{title}")
        return self

    def map(self, location: str) -> "GoogleSearchOperators":
        """Map location: map:location"""
        self.parts.append(f"map:{location}")
        return self

    def source(self, news_source: str) -> "GoogleSearchOperators":
        """News from source: source:nytimes"""
        self.parts.append(f"source:{news_source}")
        return self

    def location(self, place: str) -> "GoogleSearchOperators":
        """News from location: location:paris"""
        self.parts.append(f"location:{place}")
        return self

    def wildcard(self, pattern: str) -> "GoogleSearchOperators":
        """Wildcard: use * in pattern"""
        self.parts.append(pattern)
        return self

    def add_raw(self, operator: str) -> "GoogleSearchOperators":
        """Add raw operator string"""
        self.parts.append(operator)
        return self

    def build(self) -> str:
        """Build final query string"""
        return " ".join(self.parts)

    @staticmethod
    def quick_pdf_search(query: str, site: str | None = None) -> str:
        """Quick helper: search for PDFs"""
        ops = GoogleSearchOperators(query).filetype("pdf")
        if site:
            ops.site(site)
        return ops.build()

    @staticmethod
    def quick_academic_search(query: str) -> str:
        """Quick helper: search academic sources"""
        return (
            GoogleSearchOperators(query)
            .site("arxiv.org")
            .or_terms("", "")  # Clear or
            .add_raw(
                f"({query} site:arxiv.org) OR ({query} site:scholar.google.com) OR ({query} site:pubmed.ncbi.nlm.nih.gov)"
            )
            .build()
        )

    @staticmethod
    def quick_news_search(query: str, after_date: str | None = None) -> str:
        """Quick helper: recent news"""
        ops = GoogleSearchOperators(query)
        if after_date:
            ops.after(after_date)
        return ops.build()


# Base interface (shared helpers)
class _GoogleSearchBase:
    """Shared caching, robots, delay logic."""

    def __init__(self, config: SettingsConfig | None = None) -> None:
        self.config = config or SettingsConfig()
        self.session = requests.Session()
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}") from e
        self._check_robots()

    def _check_robots(self) -> None:
        """Check robots.txt compliance"""
        try:
            if not can_fetch("https://www.google.com", user_agent=self.config.user_agent):
                logger.warning("Google blocked by robots.txt - proceeding cautiously")
        except Exception as e:
            logger.debug(f"robots.txt check failed: {e}")

    def _is_cache_valid(self, query: str, ttl_hours: int | None = None, **kwargs) -> bool:
        """
        Check if cache is valid for given query.

        Args:
            query: Raw user query (e.g., "who is Jennie")
            ttl_hours: TTL override (default: from config)
            **kwargs: Additional params (kind, category, limit, etc.)
        """
        try:
            cached_data = self.db.get_request("google", query, **kwargs)
            if not cached_data:
                return False

            data = json.loads(cached_data)
            cached_at_str = data.get("cached_at")

            if not cached_at_str:
                return False

            cached_at = datetime.fromisoformat(cached_at_str)
            ttl = ttl_hours if ttl_hours else self.config.cache_ttl_hours

            is_valid = (datetime.now() - cached_at) < timedelta(hours=ttl)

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
            cached_data = self.db.get_request("google", query, **kwargs)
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
            query: Raw user query (NOT the full query with operators)
            data: Data to cache
            **kwargs: Additional params for cache key
        """
        try:
            # Add timestamp to data
            data["cached_at"] = datetime.now().isoformat()

            # SQLiteManager will auto-generate cache_key internally
            self.db.save_request("google", query, json.dumps(data), user_id=user_id, **kwargs)
            logger.debug(f"Cached: {query[:50]}")

        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")

    def random_delay(self, min_delay: float, jitter: float) -> None:
        """Anti-bot delay"""
        delay = min_delay + random.uniform(0, jitter)
        logger.debug(f"Anti-bot delay: {delay:.2f}s")
        time.sleep(delay)


# 1. API CLASS – Primary
class GoogleSearchAPI(_GoogleSearchBase):
    """
    Official Custom Search JSON API.
    Requires `google_api_key` + `google_cx` in config.
    """

    def __init__(self, config: SettingsConfig | None = None) -> None:
        super().__init__(config)
        if not (self.config.google_api_key and self.config.google_cx):
            raise ValueError("GoogleSearchAPI requires google_api_key and google_cx")
        self.session.headers.update({"User-Agent": self.config.user_agent})

    def search(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Public convenience method used by main.py and other callers.

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search(search_data)

        NOTE:
            Uses Custom Search JSON API:
            GET https://www.googleapis.com/customsearch/v1
                ?key=API_KEY
                &cx=CX
                &q=query
                &num=1..10
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        limit = max(1, min(search_data.max_results, 10))
        return self.search_page(
            SearchData(query=search_data.query, category=search_data.category, max_results=limit, user_id=search_data.user_id)
        )

    def search_with_operators(
        self, search_data: SearchData, operators: GoogleSearchOperators | None = None
    ) -> list[dict[str, Any]]:
        """
        Search with advanced Google operators.

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )
            operators: GoogleSearchOperators instance with operators applied

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            ops = GoogleSearchOperators("Python Programming notes").filetype("pdf")
            results = api.search_with_operators(SearchData("Python Programming notes"), operators=ops)
        """
        final_query = operators.build() if operators else search_data.query

        return self.search(
            SearchData(
                query=final_query,
                max_results=search_data.max_results,
                category=search_data.category,
                user_id=search_data.user_id
            )
        )

    def search_page(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Execute Google Custom Search API request

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim", max_results=10)
            >>> results = api.search_page(search_data)
        """
        prefix = GOOGLE_CATEGORIES.get(search_data.category.lower(), "")
        full_query = prefix + search_data.query
        num = min(search_data.max_results, 10)

        # Check cache using RAW query (SQLiteManager handles cache_key generation)
        cache_params = {"kind": "search", "category": search_data.category, "max_results": num}

        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] Google API: '{search_data.query}'")
                return cached.get("results", [])

        params = {
            "key": self.config.google_api_key,
            "cx": self.config.google_cx,
            "q": full_query,
            "num": num,
            "hl": "en",
            "gl": "us",
        }

        try:
            resp = self.session.get(GOOGLE_API_URL, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            # Check for API errors
            if "error" in data:
                error_info = data["error"]
                error_code = error_info.get("code")
                error_msg = error_info.get("message", "Unknown error")

                if error_code == _HTTP_429_TOO_MANY_REQUEST_ERROR:
                    raise APIQuotaExceeded(f"Google API quota exceeded: {error_msg}")
                else:
                    raise ScraperException(f"Google API error ({error_code}): {error_msg}")

            items = data.get("items", []) or []
            results: list[dict[str, Any]] = []

            for i in items:
                link = i.get("link")
                if not link:
                    continue

                results.append(
                    {
                        "title": i.get("title", ""),
                        "url": link,
                        "snippet": i.get("snippet", ""),
                    }
                )

            self._cache_save(
                search_data.query, {"results": results, "query": full_query}, user_id=search_data.user_id, **cache_params
            )
            logger.info(f"[API] Google: {len(results)} results for '{search_data.query}'")
            return results

        except APIQuotaExceeded:
            raise
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            if status in (_HTTP_403_FORBIDDEN_ERROR, _HTTP_429_TOO_MANY_REQUEST_ERROR):
                logger.warning(f"Google API quota/forbidden ({status}): {e}")
                raise APIQuotaExceeded(f"Google API quota exceeded or forbidden: {e}") from e
            else:
                logger.error(f"Google API HTTP error ({status}): {e}")
                raise NetworkError(f"Google API HTTP error ({status}): {e}") from e
        except requests.exceptions.Timeout as e:
            logger.error(f"Google API timeout: {e}")
            raise NetworkError(f"Google API timeout: {e}") from e
        except requests.exceptions.RequestException as e:
            logger.error(f"Google API request failed: {e}")
            raise NetworkError(f"Google API request failed: {e}") from e
        except json.JSONDecodeError as e:
            logger.error(f"Google API invalid JSON response: {e}")
            raise ParsingError(f"Google API invalid JSON response: {e}") from e
        except Exception as e:
            logger.error(f"Google API unexpected error: {e}")
            raise ScraperException(f"Google API unexpected error: {e}") from e

    # Enriched + metadata (shared with scraper)
    def get_infobox(self, url: str, user_id: int | None = None) -> dict[str, Any] | None:
        """Fetch metadata for a URL"""
        if not url or not isinstance(url, str):
            return None
        return self._fetch_page_metadata(url, "infobox", user_id=user_id)

    def extract_properties(self, url: str, properties: list[str], user_id: int | None = None) -> dict[str, Any]:
        """Extract specific properties from page metadata"""
        if not url or not properties:
            return {}
        infobox = self.get_infobox(url, user_id=user_id) or {}
        return {p: infobox.get(p) for p in properties if p in infobox}

    def _fetch_page_metadata(self, url: str, kind: str, user_id: int | None = None) -> dict | None:
        """Fetch and parse page metadata"""
        cache_params = {"kind": kind}
        # Use URL as query for metadata caching
        if self._is_cache_valid(url, ttl_hours=None, **cache_params):
            cached = self._cache_get(url, **cache_params)
            if cached:
                return cached.get(kind)

        try:
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "lxml")

            title = ""
            if soup.title and soup.title.string:
                title = soup.title.string.strip()

            description = ""
            desc_meta = soup.find("meta", {"name": "description"})
            if desc_meta and isinstance(desc_meta, dict):
                description = desc_meta.get("content", "")

            author = ""
            author_meta = soup.find("meta", {"name": "author"})
            if author_meta and isinstance(author_meta, dict):
                author = author_meta.get("content", "")

            meta = {
                "title": title,
                "description": description,
                "author": author,
                "url": url,
            }

            self._cache_save(url, {kind: meta}, user_id=user_id, **cache_params)
            return meta

        except requests.Timeout:
            logger.warning(f"Timeout fetching metadata for {url}")
            return None
        except requests.RequestException as e:
            logger.warning(f"Request failed for metadata {url}: {e}")
            return None
        except Exception as e:
            logger.warning(f"Metadata fetch failed for {url}: {e}")
            return None

    def search_enriched(
        self,
        search_data: SearchData,
        include_infobox: bool = True,
        include_properties: list[str] | None = None,
    ) -> list[dict]:
        """
        Search with enriched metadata

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            ),
            include_infobox: the snippet of the search
            include_properties: specific properties of the search (e.g. ['anotations', 'releaseDate'])

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_enriched(search_data, include_infobox=True)
        """
        results = self.search_page(
            SearchData(
                query=search_data.query,
                category=search_data.category,
                max_results=search_data.max_results,
            )
        )
        enriched: list[dict[str, Any]] = []

        for r in results:
            item: dict[str, Any] = {
                "url": r.get("url", ""),
                "title": r.get("title", ""),
                "snippet": r.get("snippet", ""),
            }

            if item["url"]:
                if include_infobox:
                    item["infobox"] = self.get_infobox(item["url"], user_id=search_data.user_id)
                if include_properties:
                    item["properties"] = self.extract_properties(
                        item["url"], include_properties or [], user_id=search_data.user_id
                    )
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
                user_id: Whether to store a perticular request to the affiliated user.
            )
            scraper: instance of WebScraper for scraping if need.
            max_crawl: no. of links to be followed.

        Returns:
            List of text of the web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_and_crawl(search_data, scraper=WebScraper())
        """
        results = self.search_page(
            SearchData(
                query=search_data.query,
                category=search_data.category,
                max_results=search_data.max_results or 10,
                user_id=search_data.user_id
            )
        )
        urls = [r["url"] for r in results[:max_crawl] if r.get("url")]
        return self._crawl_urls(urls, scraper)

    def _crawl_urls(self, urls: list[str], scraper: WebScraper | None) -> list[str]:
        """Crawl list of URLs"""
        if scraper is None:
            scraper = WebScraper(self.config)

        scraped: list[str] = []
        for url in urls:
            try:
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

        logger.info(f"Successfully crawled {len(scraped)}/{len(urls)} URLs")
        return scraped


# SCRAPER CLASS – Fallback
class GoogleSearchScraper(_GoogleSearchBase):
    """
    HTML scraping fallback.
    Uses BeautifulSoup + anti-bot headers.
    """

    def __init__(self, config: SettingsConfig | None = None) -> None:
        super().__init__(config)
        self.session.headers.update(random.choice(HEADERS_POOL))

    def _build_search_url(self, query: str, num: int) -> str:
        num = min(num, _MAX_RESULT_LIMIT)
        params = {
            "q": query,
            "num": num,
            "hl": "en",
            "gl": "us",
            "start": 0,
        }
        return f"{GOOGLE_SEARCH_URL}?{urlencode(params)}"

    def _clean_google_url(self, raw_url: str) -> str | None:
        """
        Clean Google redirect URLs and validate.

        - Unwraps /url?q=... redirects
        - Rejects URLs with credentials
        - Validates hostname
        """
        if not raw_url:
            return None

        # Handle Google redirects
        if raw_url.startswith("/url?"):
            try:
                parsed = urlparse(raw_url)
                clean = parse_qs(parsed.query).get("q", [None])[0]
                if not clean:
                    return None
                raw_url = clean
            except Exception:
                return None

        # Validate direct URLs
        if raw_url.startswith(("http://", "https://")):
            try:
                parsed = urlparse(raw_url)
                # Reject URLs with credentials
                if parsed.username or parsed.password:
                    return None

                # Validate netloc - more permissive for international domains
                if not parsed.netloc:
                    return None

                # Allow alphanumeric, dots, hyphens, underscores, and port numbers
                # Also handle IPv6 addresses [::1]
                netloc_without_port = parsed.netloc.split(":")[0]
                if netloc_without_port.startswith("[") and netloc_without_port.endswith("]"):
                    # IPv6 address
                    return raw_url
                elif re.match(r"^[\w.-]+$", netloc_without_port):
                    return raw_url
                else:
                    return None
            except Exception:
                return None

        return None

    def search(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Public convenience method matching GoogleSearchAPI.search.
        Uses HTML scraping instead of the JSON API.

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search(search_data)
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        limit = max(1, min(search_data.max_results, 10))
        return self.search_page(
            SearchData(query=search_data.query, category=search_data.category, max_results=limit, user_id=search_data.user_id)
        )

    def search_with_operators(
        self, search_data: SearchData, operators: GoogleSearchOperators | None = None
    ) -> list[dict[str, Any]]:
        """
        Search with advanced Google operators (scraper version).
        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )
            operators: GoogleSearchOperators instance with operators applied

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            ops = GoogleSearchOperators("Python Programming notes").filetype("pdf")
            results = api.search_with_operators(SearchData("Python Programming notes"), operators=ops)
        """
        final_query = operators.build() if operators else search_data.query

        return self.search(
            SearchData(
                query=final_query,
                max_results=search_data.max_results,
                category=search_data.category,
                user_id=search_data.user_id
            )
        )

    def search_page(self, search_data: SearchData) -> list[dict[str, Any]]:
        """
        Searching by scraping HTML pages

        Args:
            search_data: SearchData(
                query: Search query string (non-empty).
                category: Category for query boosting (books, entertainment, games, history, other).
                max_results: Maximum results (1-30).
                user_id: Whether to store a perticular request to the affiliated user.
            )

        Returns:
            List of dictionaries with web search results

        Raises:
            ValueError: If query is empty or limit is outside 1-30.
            ScraperException: If the GoogleSearch API call fails.

        Example:
            >>> search_data = SearchData(query="Who is Jennie Kim")
            >>> results = api.search_page(search_data)

        """
        prefix = GOOGLE_CATEGORIES.get(search_data.category.lower(), "")
        full_query = prefix + search_data.query

        cache_params = {
            "kind": "search",
            "category": search_data.category,
            "max_results": search_data.max_results,
        }

        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] Google Scraper: '{search_data.query}'")
                return cached.get("results", [])

        self.random_delay(
            getattr(self.config, "google_delay_min", 1.0),
            getattr(self.config, "google_delay_jitter", 1.0),
        )

        try:
            url = self._build_search_url(full_query, search_data.max_results)
            resp = get_with_curl(url, config=self.config, timeout=15)

            soup = BeautifulSoup(resp.text, "lxml")
            results: list[dict[str, Any]] = []

            for g in soup.find_all("div", class_="g")[: search_data.max_results]:
                try:
                    a = g.find("a")
                    if not a or not a.get("href"):
                        continue

                    raw = a["href"]
                    clean_url = self._clean_google_url(raw_url=raw)
                    if not clean_url:
                        continue

                    title_tag = a.find("h3")
                    title = title_tag.get_text(strip=True) if title_tag else "No title"

                    snippet_tag = g.find("div", {"data-snippet": True})
                    if not snippet_tag:
                        snippet_tag = g.find("span", class_="aCOpRe")
                    snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""

                    results.append(
                        {
                            "title": title,
                            "url": clean_url,
                            "snippet": snippet,
                        }
                    )
                except Exception as e:
                    logger.debug(f"Failed to parse search result: {e}")
                    continue

            self._cache_save(
                search_data.query, {"results": results, "query": full_query}, user_id=search_data.user_id, **cache_params
            )
            logger.info(f"[SCRAPE] Google: {len(results)} results for '{search_data.query}'")
            return results

        except requests.Timeout as e:
            logger.error(f"Google scraping timeout: {e}")
            raise NetworkError(f"Google scraping timeout: {e}") from e
        except requests.HTTPError as e:
            logger.error(f"Google scraping HTTP error: {e}")
            raise NetworkError(f"Google scraping HTTP error: {e}") from e
        except Exception as e:
            logger.error(f"Google scraping failed: {e}")
            raise ScraperException(f"Google scraping failed: {e}") from e

    # Reuse metadata methods from API (shared behavior)
    get_infobox = GoogleSearchAPI.get_infobox
    extract_properties = GoogleSearchAPI.extract_properties
    search_enriched = GoogleSearchAPI.search_enriched
    search_and_crawl = GoogleSearchAPI.search_and_crawl
    _crawl_urls = GoogleSearchAPI._crawl_urls
    _fetch_page_metadata = GoogleSearchAPI._fetch_page_metadata


# Unified Facade (recommended for CLI / pipeline)
class GoogleSearch:
    """
    Smart wrapper: tries API → falls back to scraper.
    Use this class everywhere in your code.
    """

    def __init__(self, config: SettingsConfig | None = None) -> None:
        self.config = config or SettingsConfig()
        self.api: GoogleSearchAPI | None = None
        self.scraper = GoogleSearchScraper(self.config)

        if self.config.google_api_key and self.config.google_cx:
            try:
                self.api = GoogleSearchAPI(self.config)
                logger.info("GoogleScraper: API mode enabled")
            except Exception as e:
                logger.warning(f"API init failed ({e}), using scraper only")
                self.api = None
        else:
            logger.info("GoogleScraper: API keys missing, using scraper only")

    def __getattr__(self, name):
        # Delegate to API if available, else scraper
        if self.api and hasattr(self.api, name):
            return getattr(self.api, name)
        return getattr(self.scraper, name)
