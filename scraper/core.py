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

"""
Ultra-fast, resource-efficient web crawler optimized for depth ≤5.

Performance optimizations:
- Concurrent fetching with asyncio + aiohttp
- Connection pooling & keepalive
- Batch DB operations with write-ahead logging
- LRU caching for robots.txt & visited URLs
- Lazy parsing (parse only when needed)
- Memory-mapped SQLite for faster I/O
- URL bloom filter for O(1) duplicate checking
"""

import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict, deque
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple
from urllib.parse import urljoin

import aiohttp
from aiohttp import ClientSession, ClientTimeout, TCPConnector
from bs4 import BeautifulSoup

from db import SQLiteManager
from scraper.config import ScraperConfig
from scraper.error import (
    DatabaseError,
    InvalidURLError,
    NetworkError,
    ParsingError,
    RobotsTxtBlocked,
    ScraperException,
)
from scraper.robots import can_fetch
from scraper.utils import (
    content_hash,
    extract_domain,
    extract_text,
    is_same_domain,
    is_text_html,
    normalize_url,
)

logger = logging.getLogger(__name__)
RAW_DIR = Path(__file__).parent.parent / ".seri_cache" / "raw"

class BloomFilter:
    """Ultra-fast probabilistic duplicate detector (no false negatives) - Async-safe"""

    def __init__(
        self,
        size: int = 1000000,
        hash_count: int = 3,
        exact_cache_size: int = 10000
    ):
        self.size = size
        self.hash_count = hash_count
        self.bit_array = [False] * size
        self._exact_cache = OrderedDict()
        self.exact_cache_size = exact_cache_size
        self._lock = asyncio.Lock()

    def _hashes(self, item: str) -> List[int]:
        """Generate multiple hash positions"""
        hashes = []
        for i in range(self.hash_count):
            h = hashlib.sha256(f"{item}{i}".encode()).hexdigest()
            hashes.append(int(h, 16) % self.size)
        return hashes

    async def add(self, item: str):
        """Add item to bloom filter (async-safe)"""
        async with self._lock:
            if len(self._exact_cache) >= self.exact_cache_size:
                self._exact_cache.popitem(last=False)
            self._exact_cache[item] = True
            for pos in self._hashes(item):
                self.bit_array[pos] = True

    async def async_contains(self, item: str) -> bool:
        """Check if item might be in set (with exact fallback) - async-safe"""
        async with self._lock:
            if item in self._exact_cache:
                return True
            return all(self.bit_array[pos] for pos in self._hashes(item))


class WebScraper:
    """
    High-performance async web crawler optimized for depth ≤5.

    Key features:
    - Async I/O with connection pooling
    - Bloom filter for fast duplicate detection
    - Batch database writes via SQLiteManager
    - Lazy HTML parsing
    - Smart rate limiting per domain
    - Integrated error handling with custom exceptions
    """

    def __init__(self, config: Optional[ScraperConfig] = None) -> None:
        self.config = config or ScraperConfig()

        # Use SQLiteManager with proper error handling
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}")

        self.visited = BloomFilter(size=self.config.bloom_filter_size)
        self.last_fetch: Dict[str, float] = {}
        self.rate_lock = asyncio.Lock()
        self.queue_lock = asyncio.Lock()

        # Create raw directory for file storage
        try:
            RAW_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"Failed to create RAW_DIR: {e}")

        # Async session (created per scrape() call)
        self.session: Optional[ClientSession] = None

        # Batch write buffer
        self._write_buffer: List[Dict[str, Any]] = []
        self._buffer_lock = asyncio.Lock()
        self.BATCH_SIZE = self.config.batch_write_size

    async def _check_robots(self, url: str) -> bool:
        """
        Async robots.txt check with error handling.

        Raises:
            RobotsTxtBlocked: If robots.txt explicitly blocks the URL
        """
        try:
            allowed = can_fetch(url, user_agent=self.config.user_agent)
            if not allowed:
                raise RobotsTxtBlocked("Blocked by robots.txt", url=url)
            return True
        except RobotsTxtBlocked:
            raise
        except Exception as e:
            logger.debug(f"robots.txt check failed for {url}: {e}")
            # Fail-open: if robots.txt cannot be fetched, allow crawling
            return True

    async def _rate_limit(self, domain: str) -> None:
        """Async rate limiting per domain"""
        if not domain:
            return

        async with self.rate_lock:
            now = time.time()
            if domain in self.last_fetch:
                elapsed = now - self.last_fetch[domain]
                if elapsed < self.config.rate_limit_sec:
                    await asyncio.sleep(self.config.rate_limit_sec - elapsed)
            self.last_fetch[domain] = time.time()

    async def _should_follow(self, url: str, parent_domain: str) -> bool:
        """Fast URL validation"""
        if await self.visited.async_contains(url):
            return False

        parent_url = f"https://{parent_domain}" if not parent_domain.startswith("http") else parent_domain
        if not is_same_domain(url, parent_url):
            return False

        if self.config.allowed_domains:
            dom = extract_domain(url)
            if dom not in self.config.allowed_domains:
                return False

        return True

    async def _fetch_page(
        self,
        session: ClientSession,
        url: str
    ) -> Optional[Tuple[bytes, int, str, str]]:
        """
        Async page fetch with PDF + HTML support.

        Returns:
            (raw_bytes, status_code, final_url, content_type) or None

        Raises:
            NetworkError: On network failures
        """
        domain = extract_domain(url)
        await self._rate_limit(domain)

        try:
            timeout = ClientTimeout(
                total=self.config.timeout,
                connect=5,
                sock_read=self.config.timeout
            )

            async with session.get(
                url,
                timeout=timeout,
                allow_redirects=True,
                proxy=self.config.proxy if hasattr(self.config, 'proxy') else None,
                headers={
                    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.9",
                    "Accept-Encoding": "gzip, deflate"
                }
            ) as resp:
                final_url = str(resp.url)
                content_type = resp.headers.get("Content-Type", "").lower()
                status_code = resp.status

                if status_code >= 400:
                    logger.debug(f"HTTP {status_code}: {url}")
                    return None

                # PDF detection
                is_pdf = (
                    "application/pdf" in content_type or
                    final_url.lower().endswith(".pdf") or
                    "pdf" in resp.headers.get("Content-Disposition", "")
                )

                # Skip non-HTML/PDF
                if not is_pdf and not is_text_html(content_type):
                    logger.debug(f"Skipping non-HTML/PDF: {content_type} → {url}")
                    return None

                # Stream response with size limit
                content = bytearray()
                async for chunk in resp.content.iter_chunked(8192):
                    content.extend(chunk)
                    if len(content) > self.config.max_response_size:
                        logger.warning(f"Response too large (> {self.config.max_response_size//1024//1024}MB): {url}")
                        return None

                raw_bytes = bytes(content)
                return raw_bytes, status_code, final_url, content_type

        except asyncio.TimeoutError:
            raise NetworkError("Timeout fetching page", url=url)
        except aiohttp.ClientError as e:
            raise NetworkError(f"Client error: {e}", url=url)
        except Exception as e:
            logger.debug(f"Fetch error {url}: {type(e).__name__}: {e}")
            return None

    async def _store_page_async(
        self,
        url: str,
        html_content: Optional[str] = None,
        plain_text: Optional[str] = None,
        markdown_content: Optional[str] = None,
        json_structure: Optional[str] = None,
        title: Optional[str] = None,
        status_code: Optional[int] = None,
        error_message: Optional[str] = None,
        skip_unchanged: bool = True
    ) -> bool:
        """
        Async batch-write to database using SQLiteManager.

        Raises:
            DatabaseError: On database operation failures
        """
        try:
            chash = content_hash(html_content) if html_content else None

            # Fast duplicate check
            if skip_unchanged and chash:
                existing = self.db.get_scraped_page(url)
                if existing and existing.get("content_hash") == chash:
                    return False

            # Buffer the write
            page_data = {
                "url": url,
                "html_content": html_content,
                "plain_text": plain_text,
                "markdown_content": markdown_content,
                "json_structure": json_structure,
                "title": title,
                "content_hash": chash,
                "status_code": status_code,
                "error_message": error_message
            }

            should_flush = False
            async with self._buffer_lock:
                self._write_buffer.append(page_data)
                if len(self._write_buffer) >= self.BATCH_SIZE:
                    should_flush = True

            if should_flush:
                await self._flush_buffer()

            return True

        except Exception as e:
            raise DatabaseError(f"Failed to store page: {e}", url=url)

    async def _flush_buffer(self):
        """Write buffered pages to DB in one transaction"""
        async with self._buffer_lock:
            if not self._write_buffer:
                return

            buffer_copy = self._write_buffer.copy()
            self._write_buffer.clear()

        # Perform DB write outside the lock
        try:
            for page_data in buffer_copy:
                self.db.save_scraped_page(**page_data)

            logger.debug(f"Flushed {len(buffer_copy)} pages to DB")

        except Exception as e:
            logger.error(f"Failed to flush buffer to DB: {e}")
            # Re-add failed items back to buffer for retry
            async with self._buffer_lock:
                self._write_buffer.extend(buffer_copy)
            raise DatabaseError(f"Failed to flush buffer: {e}")

    async def _scrape_async(
        self,
        start_url: str,
        max_depth: int,
        max_pages: Optional[int],
        skip_unchanged: bool
    ) -> List[str]:
        """
        Async BFS crawl with concurrent fetching.

        Returns:
            List of successfully scraped URLs

        Raises:
            InvalidURLError: If start_url is invalid
            RobotsTxtBlocked: If robots.txt blocks crawling
            ScraperException: For other scraping errors
        """
        if not start_url or not isinstance(start_url, str):
            raise InvalidURLError("start_url must be a non-empty string")

        try:
            start = normalize_url(start_url)
        except Exception as e:
            raise InvalidURLError(f"Invalid URL: {e}", url=start_url)

        if not start.startswith(("http://", "https://")):
            raise InvalidURLError("Invalid URL scheme", url=start)

        # Check robots.txt
        try:
            await self._check_robots(start)
        except RobotsTxtBlocked:
            logger.warning(f"Blocked by robots.txt: {start}")
            raise

        # Connection pooling for speed
        connector = TCPConnector(
            limit=20,
            limit_per_host=5,
            ttl_dns_cache=300,
            enable_cleanup_closed=True
        )

        timeout = ClientTimeout(
            total=self.config.timeout,
            connect=5,
            sock_read=10
        )

        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={"User-Agent": self.config.user_agent}
        ) as session:
            queue: deque = deque([(start, 0)])
            scraped_urls = []
            pending_tasks = set()

            while queue or pending_tasks:
                # Launch fetch tasks concurrently (up to 10 at once)
                while queue and len(pending_tasks) < 10:
                    if max_pages and len(scraped_urls) >= max_pages:
                        break

                    async with self.queue_lock:
                        if not queue:
                            break
                        url, depth = queue.popleft()

                    if await self.visited.async_contains(url):
                        continue

                    await self.visited.add(url)

                    # Launch async fetch
                    task = asyncio.create_task(
                        self._process_url(
                            session, url, depth, max_depth,
                            queue, skip_unchanged
                        )
                    )
                    pending_tasks.add(task)

                if not pending_tasks:
                    break

                # Wait for at least one task to complete
                done, pending_tasks = await asyncio.wait(
                    pending_tasks,
                    return_when=asyncio.FIRST_COMPLETED
                )

                for task in done:
                    try:
                        result = task.result()
                        if result:
                            scraped_urls.append(result)
                    except Exception as e:
                        logger.error(f"Task failed: {e}")

            # Flush any remaining buffered writes
            await self._flush_buffer()

            logger.info(f"Crawl complete: {len(scraped_urls)} pages")
            return scraped_urls

    async def _process_url(
        self,
        session: ClientSession,
        url: str,
        depth: int,
        max_depth: int,
        queue: deque,
        skip_unchanged: bool
    ) -> Optional[str]:
        """
        Process a single URL: fetch, parse (HTML or PDF), store, extract links.

        Returns:
            URL if successfully stored, None otherwise
        """
        try:
            result = await self._fetch_page(session, url)
        except (NetworkError, ScraperException) as e:
            logger.debug(f"Fetch failed for {url}: {e}")
            return None

        if not result:
            return None

        raw_bytes, status, final_url, content_type = result

        # Initialize variables
        title = ""
        plain_text = ""
        markdown_content = None
        json_structure = None
        html_content = None
        html_string = ""

        # === PDF HANDLING ===
        if "application/pdf" in content_type.lower() or final_url.lower().endswith(".pdf"):
            html_content = None  # Do not store binary PDF as HTML
            try:
                # Try Docling first
                try:
                    from scraper.docling_parser import get_docling_parser
                    parser = get_docling_parser()
                    parsed = parser.parse_bytes(
                        raw_bytes,
                        filename=final_url.split("/")[-1] or "document.pdf"
                    )

                    title = parsed.get("title", "PDF Document")
                    markdown_content = parsed.get("markdown", "")
                    plain_text = markdown_content  # Use MD as plain text for PDFs
                    json_structure = json.dumps(parsed.get("json", {})) if parsed.get("json") else None

                    logger.info(f"[PDF] Parsed with Docling → {len(plain_text)} chars")

                except ImportError:
                    # Fallback to PyMuPDF
                    logger.warning("Docling not installed, falling back to PyMuPDF")
                    import pymupdf as fitz
                    doc = fitz.open(stream=raw_bytes, filetype="pdf")
                    title = final_url.split("/")[-1]
                    plain_text = "\n\n".join(page.get_text() for page in doc)
                    doc.close()

            except ImportError as e:
                logger.error(f"PDF parsing libraries not installed: {e}")
                return None
            except Exception as e:
                logger.warning(f"PDF parsing failed for {final_url}: {e}")
                return None

        # === HTML HANDLING ===
        else:
            try:
                html_string = raw_bytes.decode("utf-8", errors="replace")
            except Exception as e:
                raise ParsingError(f"Failed to decode HTML: {e}", url=final_url)

            if not html_string:
                return None

            try:
                soup = BeautifulSoup(html_string, "lxml")
                title = soup.title.string.strip() if soup.title and soup.title.string else ""
                plain_text = extract_text(soup) if len(html_string) < 500_000 else ""
                html_content = html_string

                # Use docling for HTML as well (for MD + JSON structure)
                try:
                    from scraper.docling_parser import get_docling_parser
                    parser = get_docling_parser()
                    parsed_html = parser.parse_html(html_string, url=final_url)
                    markdown_content = parsed_html.get("markdown")
                    json_structure = json.dumps(parsed_html.get("json", {})) if parsed_html.get("json") else None
                except Exception as e:
                    logger.debug(f"Docling HTML parsing failed: {e}")
                    # Not critical, continue without MD/JSON

            except Exception as e:
                raise ParsingError(f"Failed to parse HTML: {e}", url=final_url)

        # === STORE IN DB ===
        try:
            stored = await self._store_page_async(
                url=final_url,
                html_content=html_content,
                plain_text=plain_text,
                markdown_content=markdown_content,
                json_structure=json_structure,
                title=title,
                status_code=status,
                skip_unchanged=skip_unchanged
            )
        except DatabaseError as e:
            logger.error(f"Failed to store page {final_url}: {e}")
            return None

        if not stored:
            return None

        logger.info(f"[{depth}] {final_url} → {len(plain_text)} chars")

        # === LINK EXTRACTION (ONLY FOR HTML) ===
        if depth < max_depth and "application/pdf" not in content_type.lower() and html_string:
            domain = extract_domain(final_url)
            soup = BeautifulSoup(html_string, "lxml")

            for link in soup.find_all("a", href=True, limit=self.config.max_links_per_page):
                try:
                    next_url = urljoin(final_url, link["href"])
                    next_url = normalize_url(next_url)

                    if (
                        not await self.visited.async_contains(next_url)
                        and await self._should_follow(next_url, domain)
                    ):
                        # Check robots.txt asynchronously
                        try:
                            if await self._check_robots(next_url):
                                async with self.queue_lock:
                                    queue.append((next_url, depth + 1))
                        except RobotsTxtBlocked:
                            logger.debug(f"Link blocked by robots.txt: {next_url}")
                            continue

                except Exception as e:
                    logger.debug(f"Link extraction error: {e}")
                    continue

        return final_url

    def scrape(
        self,
        start_url: str,
        max_depth: Optional[int] = None,
        max_pages: Optional[int] = None,
        skip_unchanged: bool = True,
    ) -> Generator[str, None, None]:
        """
        Synchronous wrapper for async scraping.

        Yields:
            URLs as they are scraped

        Raises:
            InvalidURLError: If start_url is invalid
            RobotsTxtBlocked: If robots.txt blocks crawling
            ScraperException: For other scraping errors
        """
        max_depth = max_depth if max_depth is not None else self.config.max_depth

        # Check if we're already in an async context
        try:
            loop = asyncio.get_running_loop()
            raise RuntimeError(
                "scrape() cannot be called from an async context. "
                "Use asyncio.run() in a separate thread or call _scrape_async() directly."
            )
        except RuntimeError as e:
            if "cannot be called from an async context" in str(e):
                raise
            # No running loop, we can create one
            pass

        # Run async scraper
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            urls = loop.run_until_complete(
                self._scrape_async(start_url, max_depth, max_pages, skip_unchanged)
            )

            # Yield results
            for url in urls:
                yield url

        finally:
            loop.close()
            asyncio.set_event_loop(None)

    def scrape_enriched(
        self,
        start_url: str,
        max_depth: Optional[int] = None,
        max_pages: Optional[int] = None,
        include_metadata: bool = False,
        skip_unchanged: bool = True,
    ) -> Generator[Dict[str, Any], None, None]:
        """Enriched crawl with metadata"""
        for url in self.scrape(start_url, max_depth, max_pages, skip_unchanged):
            if include_metadata:
                page_data = self.db.get_scraped_page(url)
                if page_data:
                    yield {
                        "url": url,
                        "title": page_data.get("title", ""),
                        "snippet": (page_data.get("plain_text") or "")[:500],
                        "markdown": page_data.get("markdown_content"),
                        "json": page_data.get("json_structure")
                    }
                else:
                    yield {"url": url}
            else:
                yield {"url": url}

    def get_cached_page(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached page from DB using SQLiteManager.

        Returns:
            Dict with page data or None if not found
        """
        try:
            return self.db.get_scraped_page(url)
        except Exception as e:
            logger.error(f"Failed to retrieve cached page {url}: {e}")
            return None
