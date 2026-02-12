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

import asyncio
import logging
from typing import Any

from seri_db import SQLiteManager
from seri_utils.models import PageData
from seri_utils.utils import content_hash

logger = logging.getLogger(__name__)


class PageStorer:
    """Handles batching and writing to SQLite"""

    def __init__(self, batch_size: int = 50):
        """
        Initialize the page storer.

        Args:
            batch_size: Number of pages to batch before flushing

        Raises:
            RuntimeError: If database cannot be initialized
        """
        try:
            self.db = SQLiteManager()
            logger.info("SQLiteManager initialized successfully")
        except Exception as e:
            error_msg = f"Cannot initialize database: {type(e).__name__}: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e

        self._buffer: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self.BATCH_SIZE = max(1, batch_size)  # Ensure positive batch size
        self._total_stored = 0
        self._total_skipped = 0

        logger.info(f"PageStorer initialized with batch_size={self.BATCH_SIZE}")

    async def store_page(
        self,
        page_data: PageData,
        skip_unchanged: bool = True
    ) -> bool:
        """
        Store a page in the database (batched).

        Args:
            page_data: Page data to store
            skip_unchanged: Skip if content hash matches existing page

        Returns:
            bool: True if stored, False if skipped

        Raises:
            ValueError: If page_data is invalid
            RuntimeError: On database errors
        """
        if not page_data.url:
            raise ValueError("page_data.url cannot be empty")

        try:
            # Calculate content hash if we have HTML content
            chash = None
            if page_data.html_content:
                try:
                    chash = content_hash(page_data.html_content)
                except Exception as e:
                    logger.warning(f"Failed to compute content hash for {page_data.url}: {e}")

            # Check if content is unchanged
            if skip_unchanged and chash:
                try:
                    existing = self.db.get_scraped_page(page_data.url)
                    if existing and existing.get("content_hash") == chash:
                        logger.debug(f"Skipping unchanged page: {page_data.url}")
                        self._total_skipped += 1
                        return False
                except Exception as e:
                    logger.warning(f"Error checking existing page {page_data.url}: {e}")
                    # Continue with storing

            # Prepare page data for storage
            page = {
                "url": page_data.url,
                "html_content": page_data.html_content,
                "plain_text": page_data.plain_text,
                "markdown_content": page_data.markdown_content,
                "json_structure": page_data.json_structure,
                "title": page_data.title,
                "content_hash": chash,
                "links": page_data.links,
                "status_code": page_data.status_code,
            }

            # Add to buffer
            async with self._lock:
                self._buffer.append(page)
                buffer_size = len(self._buffer)

                # Flush if buffer is full
                if buffer_size >= self.BATCH_SIZE:
                    await self._flush_locked()

            logger.debug(f"Buffered page: {page_data.url} (buffer: {buffer_size}/{self.BATCH_SIZE})")
            return True

        except ValueError:
            raise  # Re-raise validation errors

        except Exception as e:
            error_msg = f"Error storing page {page_data.url}: {type(e).__name__}: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e

    async def flush(self):
        """Flush buffered pages to database (public method with locking)"""
        async with self._lock:
            await self._flush_locked()

    async def _flush_locked(self):
        """Internal flush method (must be called with lock held)"""
        if not self._buffer:
            logger.debug("Flush called but buffer is empty")
            return

        items = self._buffer.copy()
        self._buffer.clear()

        logger.info(f"Flushing {len(items)} pages to database...")

        try:
            # Store each item
            stored_count = 0
            failed_count = 0

            for item in items:
                try:
                    self.db.save_scraped_page(PageData(
                        url=item['url'],
                        title=item.get('title'),
                        html_content=item.get('html_content'),
                        plain_text=item.get('plain_text'),
                        markdown_content=item.get('markdown_content'),
                        json_structure=item.get('json_structure'),
                        content_hash=item.get('content_hash'),
                        links=item.get('links'),
                        status_code=item.get('status_code')
                    ))
                    stored_count += 1
                except Exception as e:
                    logger.error(f"Failed to save page {item.get('url', 'unknown')}: {e}")
                    failed_count += 1
                    # Re-add failed items to buffer for retry
                    self._buffer.append(item)

            self._total_stored += stored_count

            logger.info(
                f"Flush complete: {stored_count} stored, {failed_count} failed. "
                f"Total stored: {self._total_stored}, skipped: {self._total_skipped}"
            )

            if failed_count > 0:
                logger.warning(
                    f"{failed_count} pages failed to save and were re-buffered for retry"
                )

        except Exception as e:
            error_msg = f"Batch write failed: {type(e).__name__}: {e}"
            logger.error(error_msg)
            # Re-add all items to buffer
            async with self._lock:
                self._buffer.extend(items)
            raise RuntimeError(error_msg) from e

    def get_scraped_page(self, url: str) -> dict | None:
        """
        Retrieve a previously scraped page.

        Args:
            url: URL to retrieve

        Returns:
            dict | None: Page data or None if not found
        """
        if not url:
            logger.warning("get_scraped_page called with empty URL")
            return None

        try:
            page = self.db.get_scraped_page(url)

            if page:
                logger.debug(f"Retrieved cached page: {url}")
            else:
                logger.debug(f"No cached page found for: {url}")

            return page

        except Exception as e:
            logger.error(f"Error retrieving page {url}: {type(e).__name__}: {e}")
            return None

    def get_stats(self) -> dict[str, int]:
        """Get storage statistics"""
        return {
            "total_stored": self._total_stored,
            "total_skipped": self._total_skipped,
            "buffer_size": len(self._buffer),
            "batch_size": self.BATCH_SIZE,
        }

    async def close(self):
        """Close the storer and flush any remaining data"""
        try:
            await self.flush()
            logger.info("PageStorer closed and flushed")
        except Exception as e:
            logger.error(f"Error during close: {e}")
            raise

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
        return False  # Don't suppress exceptions
