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
Minimal synchronous robots.txt checker.
Uses get_with_curl from http_utils.
Fails closed: any problem → returns False (do not scrape).
No cache, no async, no retries.
"""

import logging
import urllib.parse
import urllib.robotparser

from seri_utils.constant import (
    _HTTP_400_BAD_REQUEST_ERROR,
    _HTTP_404_NOT_FOUND_ERROR,
    _HTTP_500_INTERNAL_SERVER_ERROR,
)
from seri_utils.error import NetworkError

from .http_utils import get_with_curl

logger = logging.getLogger(__name__)

USER_AGENT = "SeriBot"  # You can override this in config if needed later


def can_fetch(url: str, user_agent: str = USER_AGENT, timeout: float = 8.0) -> bool:
    """
    Check if robots.txt allows fetching the given URL.

    Returns:
        bool: True only if explicitly allowed by robots.txt.
              False in ALL other cases:
              - robots.txt fetch failed
              - robots.txt parse failed
              - explicitly disallowed
              - bad HTTP status (except 404)
              - timeout, network error, etc.

    This is fail-closed: errors block scraping.
    """
    if not url:
        logger.warning("can_fetch called with empty URL → blocked")
        return False

    try:
        parsed = urllib.parse.urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            logger.warning(f"Invalid URL structure: {url} → blocked")
            return False

        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

        logger.debug(f"Checking robots.txt: {robots_url}")

        # Fetch robots.txt using our unified getter (curl_cffi → requests fallback)
        resp = get_with_curl(
            url=robots_url,
            timeout=int(timeout),  # seconds, rounded
            headers={"User-Agent": user_agent},
        )

        status = resp.status_code

        if status == _HTTP_404_NOT_FOUND_ERROR:
            logger.debug("No robots.txt found (404) → allowed")
            return True

        if status >= _HTTP_500_INTERNAL_SERVER_ERROR:
            logger.warning(f"Server error {status} fetching robots.txt → blocked")
            return False

        if status >= _HTTP_400_BAD_REQUEST_ERROR:
            logger.warning(f"Client error {status} fetching robots.txt → blocked")
            return False

        # Success: parse it
        content = resp.text  # requests / curl_cffi both give .text
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)
        rp.parse(content.splitlines())

        allowed = rp.can_fetch(useragent=user_agent, url=url)

        if not allowed:
            logger.info(f"robots.txt explicitly blocks {url} for {user_agent} → blocked")
            return False

        logger.debug(f"robots.txt allows {url}")
        return True

    except NetworkError as e:
        logger.error(f"Network error fetching robots.txt for {url}: {e} → blocked")
        return False

    except Exception as e:
        logger.error(
            f"Unexpected error checking robots.txt for {url}: "
            f"{type(e).__name__}: {e} → blocked"
        )
        return False
