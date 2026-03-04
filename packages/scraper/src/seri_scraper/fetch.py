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
Simple synchronous page fetcher using curl_cffi (with requests fallback).
Designed for single-page scraping — no concurrency, no rate limiting here.
"""

import logging

from seri_utils.config import SettingsConfig
from seri_utils.constant import _HTTP_400_BAD_REQUEST_ERROR
from seri_utils.error import NetworkError
from seri_utils.utils import is_text_html

from .http_utils import get_with_curl

logger = logging.getLogger(__name__)


def fetch_page(
    url: str,
    config: SettingsConfig | None = None,
    max_response_size: int = 10_000_000,  # 10 MB default safeguard
) -> tuple[bytes, int, str, str] | None:
    """
    Fetch a single webpage.

    Returns:
        (content_bytes, status_code, final_url, content_type)  on success
        None on any failure (logged)

    Raises:
        NetworkError: only on critical unexpected issues (rare)
    """
    if not url or not url.startswith(("http://", "https://")):
        logger.error(f"Invalid URL: {url}")
        return None

    config = config or SettingsConfig()

    try:
        logger.debug(f"Fetching: {url}")

        # Use our unified getter (curl_cffi → requests fallback)
        resp = get_with_curl(
            url=url,
            config=config,
            timeout=config.timeout,
        )

        status = resp.status_code
        final_url = resp.url
        content_type = resp.headers.get("Content-Type", "").lower()
        content = resp.content  # bytes

        # Basic HTTP error check
        if status >= _HTTP_400_BAD_REQUEST_ERROR:
            logger.info(f"HTTP error {status} for {url}")
            return None

        # Size safeguard
        if len(content) > max_response_size:
            logger.warning(
                f"Response too large ({len(content)} bytes) for {url} — skipped"
            )
            return None

        if len(content) == 0:
            logger.warning(f"Empty response from {url}")
            return None

        # Only accept HTML for now (you can extend later for PDF etc.)
        if not is_text_html(content_type):
            logger.debug(f"Non-HTML content-type: {content_type} → skipped")
            return None

        logger.info(
            f"Fetched {final_url} ({len(content):,} bytes, {content_type}, HTTP {status})"
        )

        return content, status, str(final_url), content_type

    except NetworkError as e:
        logger.error(f"Network failure fetching {url}: {e}")
        return None

    except Exception as e:
        logger.error(f"Unexpected error fetching {url}: {type(e).__name__}: {e}")
        return None
