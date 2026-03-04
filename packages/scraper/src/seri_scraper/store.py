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
Ultra-simple synchronous page storage to SQLite.
Single insert only — no batching or buffering.
"""

import hashlib
import logging

from seri_db import SQLiteManager
from seri_utils.models import PageData
from seri_utils.utils import content_hash  # assuming this exists; fallback below if needed

logger = logging.getLogger(__name__)


class PageStorer:
    """Handles storing one scraped page at a time."""

    def __init__(self):
        try:
            self.db = SQLiteManager()
            logger.info("SQLiteManager initialized")
        except Exception as e:
            msg = f"Failed to initialize database: {type(e).__name__}: {e}"
            logger.error(msg)
            raise RuntimeError(msg) from e

    def store_page(
        self,
        page_data: PageData,
        skip_unchanged: bool = True
    ) -> bool:
        """
        Store a single page. Returns True if stored, False if skipped (unchanged).

        Raises:
            ValueError: invalid data
            RuntimeError: DB error
        """
        if not page_data.url:
            raise ValueError("page_data.url cannot be empty")

        try:
            chash = None
            if page_data.html_content:
                chash = content_hash(page_data.html_content)
            elif page_data.plain_text:
                # fallback hash if no html
                chash = hashlib.sha256(page_data.plain_text.encode('utf-8', errors='replace')).hexdigest()

            # Optional skip if unchanged
            if skip_unchanged and chash:
                existing = self.db.get_scraped_page(page_data.url)
                if existing and existing.get("content_hash") == chash:
                    logger.debug(f"Skipping unchanged page: {page_data.url}")
                    return False

            # Prepare minimal data
            to_save = PageData(
                url=page_data.url,
                title=page_data.title or "",
                html_content=page_data.html_content,
                plain_text=page_data.plain_text or "",
                markdown_content=page_data.markdown_content,
                content_hash=chash,
                status_code=page_data.status_code or 0,
                # links omitted — single page, no need
            )

            self.db.save_scraped_page(to_save)
            logger.info(f"Stored page: {page_data.url}")
            return True

        except ValueError:
            raise

        except Exception as e:
            msg = f"Failed to store page {page_data.url}: {type(e).__name__}: {e}"
            logger.error(msg)
            raise RuntimeError(msg) from e

    def get_scraped_page(self, url: str) -> dict | None:
        """Retrieve existing page data (for checking duplicates or debugging)."""
        if not url:
            return None
        try:
            return self.db.get_scraped_page(url)
        except Exception as e:
            logger.error(f"Failed to retrieve {url}: {e}")
            return None

    def close(self):
        """Optional: close DB connection if SQLiteManager supports it."""
        try:
            # If SQLiteManager has a close() method, call it
            if hasattr(self.db, 'close'):
                self.db.close()
            logger.debug("PageStorer closed")
        except Exception as e:
            logger.warning(f"Error closing DB: {e}")
