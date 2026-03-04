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
Minimal single-page synchronous web scraper.
Checks robots.txt → fetches → parses → stores → done.
"""

import logging
from typing import Any

from seri_utils.config import SettingsConfig
from seri_utils.error import (
    InvalidURLError,
    ParsingError,
    RobotsTxtBlocked,
)
from seri_utils.models import PageData
from seri_utils.utils import content_hash, normalize_url

from .fetch import fetch_page
from .parse import process_content, validate_parsed_content
from .robots import can_fetch
from .store import PageStorer

logger = logging.getLogger(__name__)


class WebScraper:
    """
    Simple single-page scraper.
    Usage:
        scraper = WebScraper()
        result = scraper.scrape("https://example.com")
    """

    def __init__(self, config: SettingsConfig | None = None):
        self.config = config or SettingsConfig()
        self.storer = PageStorer()

    def scrape(
        self,
        url: str,
        skip_unchanged: bool = True,
    ) -> dict[str, Any] | None:
        """
        Scrape exactly one page.

        Args:
            url: The page to scrape
            skip_unchanged: If True and content hash matches DB, skip storing

        Returns:
            dict with parsed data (title, plain_text, markdown, etc.) on success
            None if skipped (unchanged) or failed non-critically
            Raises on critical errors (invalid URL, robots block, etc.)
        """
        url = normalize_url(url)
        if not url.startswith(("http://", "https://")):
            raise InvalidURLError("URL must start with http:// or https://", url=url)

        # 1. Robots.txt check (fail-closed)
        if not can_fetch(url, user_agent=self.config.user_agent):
            raise RobotsTxtBlocked(
                "Blocked by robots.txt or robots.txt check failed", url=url
            )

        # 2. Fetch the page
        fetch_result = fetch_page(
            url=url,
            config=self.config,
            max_response_size=self.config.max_response_size or 10_000_000
        )

        if not fetch_result:
            logger.warning(f"Fetch failed or skipped for {url}")
            return None

        raw_bytes, status, final_url, content_type = fetch_result

        # 3. Parse content
        try:
            parsed = process_content(raw_bytes, final_url, content_type)
        except ParsingError as e:
            logger.error(f"Parsing failed for {final_url}: {e}")
            return None

        if not validate_parsed_content(parsed, final_url):
            logger.warning(f"Parsed content invalid/empty for {final_url}")
            return None

        # 4. Prepare PageData
        page_data = PageData(
            url=final_url,
            title=parsed.get("title", ""),
            html_content=raw_bytes.decode("utf-8", errors="replace") if raw_bytes else None,
            plain_text=parsed.get("plain_text", ""),
            markdown_content=parsed.get("markdown"),
            content_hash=content_hash(raw_bytes.decode("utf-8", errors="replace") if raw_bytes else ""),
            status_code=status,
        )

        # 5. Store (or skip if unchanged)
        stored = self.storer.store_page(page_data, skip_unchanged=skip_unchanged)

        if not stored:
            logger.info(f"Page {final_url} was unchanged → not re-stored")
            return None

        logger.info(f"Successfully scraped and stored: {final_url}")

        # Return the parsed result for caller
        return {
            "url": final_url,
            "title": page_data.title,
            "plain_text": page_data.plain_text,
            "markdown": page_data.markdown_content,
            "status_code": page_data.status_code,
            "stored": True,
        }

    def close(self):
        """Clean up (close DB if needed)"""
        self.storer.close()


# Optional simple CLI entry point for testing
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python core.py <url>")
        sys.exit(1)

    scraper = WebScraper()
    try:
        result = scraper.scrape(sys.argv[1])
        if result:
            print("Success!")
            print("Title:", result["title"])
            print("Markdown preview:", result["markdown"][:300] if result["markdown"] else "No markdown")
        else:
            print("Skipped or failed (check logs)")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        scraper.close()
