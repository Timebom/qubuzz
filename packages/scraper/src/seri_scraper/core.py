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

# core.py
# Copyright 2025 Timebom (Shvet Saravade)
# Licensed under the Apache License, Version 2.0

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
import logging
from collections import deque
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

import aiohttp
from aiohttp import ClientTimeout, TCPConnector

# Import curl-cffi unconditionally (no try/except)
from curl_cffi.requests import AsyncSession as CurlAsyncSession
from seri_utils.config import SettingsConfig
from seri_utils.constant import _CONCURRENT_TASKS_NUMBER
from seri_utils.error import (
    InvalidURLError,
    RobotsTxtBlocked,
)
from seri_utils.utils import (
    extract_domain,
    is_same_domain,
    join_url,
    normalize_url,
)

from .bloom import BloomFilter
from .fetch import fetch_page, rate_limit
from .parse import process_content
from .robots import can_fetch
from .store import PageData, PageStorer

logger = logging.getLogger(__name__)

@dataclass
class ProcessUrlData:
    url: str
    depth: int
    max_depth: int
    queue: deque


class WebScraper:
    """
    High-performance async web crawler optimized for depth ≤5.

    Uses curl-cffi (with Chrome impersonation) by default for better TLS fingerprinting.
    If curl-cffi request fails (network, TLS, etc.), automatically falls back to aiohttp
    for the remainder of the crawl session.
    """

    def __init__(self, config: SettingsConfig | None = None) -> None:
        self.config = config or SettingsConfig()
        self.db = PageStorer()
        self.visited = BloomFilter(size=self.config.bloom_filter_size)
        self.last_fetch: dict[str, float] = {}
        self.rate_lock = asyncio.Lock()

        # Session will be set in _scrape_async based on runtime success
        self.session: Any | None = None  # Can be CurlAsyncSession or ClientSession
        self._write_buffer: list[dict[str, Any]] = []

        # Flag to track if we have already fallen back
        self._using_curl = True

    async def _check_robots(self, url: str) -> bool:
        try:
            allowed = can_fetch(url, user_agent=self.config.user_agent)
            if not allowed:
                raise RobotsTxtBlocked("Blocked by robots.txt", url=url)
            return True
        except RobotsTxtBlocked:
            raise
        except Exception as e:
            logger.debug(f"robots.txt check failed for {url}: {e}")
            return True

    async def _should_follow(self, url: str, parent_domain: str) -> bool:
        if await self.visited.async_contains(url):
            return False
        if not is_same_domain(url, f"https://{parent_domain}"):
            return False
        return not self.config.allowed_domains or extract_domain(url) in self.config.allowed_domains

    async def _scrape_async(
        self,
        start_url: str,
        max_depth: int,
        max_pages: int | None,
        skip_unchanged: bool
    ) -> list[str]:
        start = normalize_url(start_url)
        if not start.startswith(("http://", "https://")):
            raise InvalidURLError("Invalid URL scheme", url=start_url)

        await self._check_robots(start)

        try:
            # Prefer curl-cffi
            self.session = CurlAsyncSession(
                impersonate="chrome110",
                timeout=self.config.timeout,
                headers={"User-Agent": self.config.user_agent}
            )
            logger.info("Using curl-cffi AsyncSession with Chrome impersonation")
            self._using_curl = True
        except Exception as e:  # Only happens if curl_cffi itself fails to instantiate
            logger.warning(f"curl-cffi session creation failed: {e}. Falling back to aiohttp.")
            connector = TCPConnector(limit=20, limit_per_host=5, ttl_dns_cache=300, enable_cleanup_closed=True)
            timeout = ClientTimeout(total=self.config.timeout, connect=5, sock_read=10)
            self.session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers={"User-Agent": self.config.user_agent}
            )
            self._using_curl = False

        async with self.session:
            queue: deque = deque([(start, 0)])
            scraped_urls = []
            pending_tasks = set()

            while queue or pending_tasks:
                while queue and len(pending_tasks) < _CONCURRENT_TASKS_NUMBER:
                    if max_pages and len(scraped_urls) >= max_pages:
                        break

                    url, depth = queue.popleft()

                    if await self.visited.async_contains(url):
                        continue

                    await self.visited.add(url)

                    task = asyncio.create_task(
                        self._process_url(
                            self.session,
                            ProcessUrlData(url=url, depth=depth, max_depth=max_depth, queue=queue),
                            skip_unchanged
                        )
                    )
                    pending_tasks.add(task)

                if not pending_tasks:
                    break

                done, pending_tasks = await asyncio.wait(
                    pending_tasks, return_when=asyncio.FIRST_COMPLETED
                )

                for task in done:
                    try:
                        result = task.result()
                        if result:
                            scraped_urls.append(result)
                    except Exception as e:
                        logger.error(f"Task failed: {e}")

            await self.db.flush()
            logger.info(f"Crawl complete: {len(scraped_urls)} pages")
            return scraped_urls

    async def _process_url(
        self,
        session: Any,  # CurlAsyncSession | ClientSession
        process_url_data: ProcessUrlData,
        skip_unchanged: bool
    ) -> str | None:
        domain = extract_domain(process_url_data.url)
        await rate_limit(domain, self.last_fetch, self.rate_lock, self.config.rate_limit_sec)

        # Fetch with fallback logic inside fetch_page (see updated fetch.py below)
        result = await fetch_page(session, process_url_data.url, self.config)
        if not result:
            return None

        raw_bytes, status, final_url, content_type = result

        parsed = await process_content(raw_bytes, final_url, content_type, self.config)

        stored = await self.db.store_page(
            PageData(
                url=final_url,
                title=parsed.get("title"),
                html_content=parsed.get("html_content"),
                plain_text=parsed.get("plain_text"),
                markdown_content=parsed.get("markdown"),
                json_structure=parsed.get("json_structure"),
                status_code=status
            ),
            skip_unchanged=skip_unchanged
        )

        if not stored:
            return None

        logger.info(f"[{process_url_data.depth}] {final_url} → {len(parsed.get('plain_text',''))} chars")

        if process_url_data.depth < process_url_data.max_depth and parsed.get("soup") is not None:
            soup = parsed["soup"]
            parent_domain = extract_domain(final_url)

            for link in soup.find_all("a", href=True, limit=self.config.max_links_per_page):
                try:
                    next_url = join_url(final_url, link["href"])
                    if (
                        not await self.visited.async_contains(next_url)
                        and await self._should_follow(next_url, parent_domain)
                        and await self._check_robots(next_url)
                    ):
                        process_url_data.queue.append((next_url, process_url_data.depth + 1))
                except Exception:
                    continue

        return final_url

    # ── Public API ────────────────────────────────────────────────────────

    async def scrape(
        self,
        start_url: str,
        max_depth: int | None = None,
        max_pages: int | None = None,
        skip_unchanged: bool = True,
    ) -> list[str]:
        """
        Asynchronously scrape pages starting from start_url.

        Returns:
            List of successfully scraped/final URLs
        """
        max_depth = max_depth if max_depth is not None else self.config.max_depth

        # No need to detect loop — we're already async
        urls = await self._scrape_async(
            start_url,
            max_depth=max_depth,
            max_pages=max_pages,
            skip_unchanged=skip_unchanged
        )

        return urls

    def scrape_old(
        self,
        start_url: str,
        max_depth: int | None = None,
        max_pages: int | None = None,
        skip_unchanged: bool = True,
    ) -> Generator[str, None, None]:
        max_depth = max_depth if max_depth is not None else self.config.max_depth

        # Try to get the currently running loop
        try:
            loop = asyncio.get_running_loop()
            # If we reach here → there is already a running loop
            # Run the coroutine directly inside the existing loop
            urls = loop.run_until_complete(
                self._scrape_async(start_url, max_depth, max_pages, skip_unchanged)
            )
            yield from urls

        except RuntimeError as e:
            # "no running event loop" → safe to create a new one (normal sync script)
            if "no running event loop" not in str(e):
                raise  # re-raise if it's a different error

            # Create and use a fresh loop (terminal / plain python script)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                urls = loop.run_until_complete(
                    self._scrape_async(start_url, max_depth, max_pages, skip_unchanged)
                )
                yield from urls
            finally:
                loop.close()
                # Optional: reset to None so we don't interfere with future runs
                asyncio.set_event_loop(None)

    def get_cached_page(self, url: str) -> dict[str, Any] | None:
        try:
            return self.db.get_scraped_page(url)
        except Exception as e:
            logger.error(f"Failed to get cached page {url}: {e}")
            return None
