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

    def __init__(self):
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise RuntimeError(f"Cannot initialize DB: {e}") from e

        self._buffer: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self.BATCH_SIZE = 50   # you can move to config later

    async def store_page(
        self,
        page_data: PageData,
        skip_unchanged: bool = True
    ) -> bool:
        chash = content_hash(page_data.html_content) if page_data.html_content else None

        if skip_unchanged and chash:
            existing = self.db.get_scraped_page(page_data.url)
            if existing and existing.get("content_hash") == chash:
                return False

        page = {
            "url": page_data.url,
            "html_content": page_data.html_content,
            "plain_text": page_data.plain_text,
            "markdown_content": page_data.markdown_content,
            "json_structure": page_data.json_structure,
            "title": page_data.title,
            "content_hash": chash,
            "status_code": page_data.status_code,
        }

        async with self._lock:
            self._buffer.append(page)
            if len(self._buffer) >= self.BATCH_SIZE:
                await self.flush()

        return True

    async def flush(self):
        async with self._lock:
            if not self._buffer:
                return
            items = self._buffer.copy()
            self._buffer.clear()

        try:
            for item in items:
                self.db.save_scraped_page(**item)
            logger.debug(f"Flushed {len(items)} pages")
        except Exception as e:
            logger.error(f"Batch write failed: {e}")
            async with self._lock:
                self._buffer.extend(items)  # retry later
            raise

    def get_scraped_page(self, url: str) -> dict | None:
        return self.db.get_scraped_page(url)
