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
Reusable curl_cffi-based HTTP client with fallback to requests.
Designed to be imported and used by any scraper or fetcher.
"""

import logging
import random
import typing
from typing import Any

import requests  # fallback
from curl_cffi import BrowserTypeLiteral
from curl_cffi import requests as curl_requests
from seri_utils.config import SettingsConfig
from seri_utils.error import NetworkError

logger = logging.getLogger(__name__)

# Common browser-like headers pool (can be extended)
BROWSER_HEADERS_POOL = [
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/129.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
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
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    },
]
BROWSER_IMPERSONATE = ['edge99', 'edge101', 'chrome99', 'chrome100', 'chrome101', 'chrome104', 'chrome107', 'chrome110', 'chrome116', 'chrome119', 'chrome120', 'chrome123', 'chrome124', 'chrome131', 'chrome133a', 'chrome136', 'chrome142', 'chrome99_android', 'chrome131_android', 'safari153', 'safari155', 'safari170', 'safari172_ios', 'safari180', 'safari180_ios', 'safari184', 'safari184_ios', 'safari260', 'safari2601', 'safari260_ios', 'firefox133', 'firefox135', 'firefox144', 'tor145', 'chrome', 'edge', 'safari', 'safari_ios', 'safari_beta', 'safari_ios_beta', 'chrome_android', 'firefox', 'safari15_3', 'safari15_5', 'safari17_0', 'safari17_2_ios', 'safari18_0', 'safari18_0_ios', 'safari18_4', 'safari18_4_ios']


def _pick_impersonate(impersonate: str | None) -> BrowserTypeLiteral:
    choice = impersonate if impersonate in BROWSER_IMPERSONATE else random.choice(BROWSER_IMPERSONATE)
    return typing.cast("BrowserTypeLiteral", choice)


def create_curl_session(
    config: SettingsConfig | None = None,
    impersonate: str | None = 'chrome110',
    timeout: int = 15,
    headers: dict | None = None,
) -> curl_requests.Session:
    """
    Create a curl_cffi session with browser impersonation.

    Returns:
        curl_requests.Session
    """
    config = config or SettingsConfig()
    valid_impersonate: BrowserTypeLiteral = 'chrome110'
    if impersonate and impersonate in BROWSER_IMPERSONATE:
        valid_impersonate = typing.cast("BrowserTypeLiteral", impersonate or random.choice(BROWSER_IMPERSONATE))
    else:
        valid_impersonate = typing.cast("BrowserTypeLiteral", random.choice(BROWSER_IMPERSONATE))

    try:
        session = curl_requests.Session(
            impersonate=valid_impersonate,
            timeout=timeout or config.timeout,
        )

        # Apply random browser-like headers
        base_headers = random.choice(BROWSER_HEADERS_POOL).copy()
        if headers:
            base_headers.update(headers)
        base_headers["User-Agent"] = config.user_agent  # respect config override

        session.headers.update(base_headers)

        logger.debug(f"curl_cffi session created (impersonate={impersonate})")
        return session

    except Exception as e:
        logger.warning(f"Failed to create curl_cffi session: {e}. Will fall back later.")
        raise


async def async_create_curl_session(
    config: SettingsConfig | None = None,
    impersonate: str | None = "chrome110",
    timeout: int = 15,
    extra_headers: dict | None = None,
) -> curl_requests.AsyncSession:
    """Create an async curl_cffi AsyncSession. Raises RuntimeError on failure."""
    config = config or SettingsConfig()
    try:
        session = curl_requests.AsyncSession(
            impersonate=_pick_impersonate(impersonate),
            timeout=timeout or config.timeout,
        )
        headers = random.choice(BROWSER_HEADERS_POOL).copy()
        if extra_headers:
            headers.update(extra_headers)
        headers["User-Agent"] = config.user_agent
        session.headers.update(headers)
        logger.debug(f"curl_cffi async session created (impersonate={impersonate})")
        return session
    except Exception as exc:
        raise RuntimeError(f"curl_cffi async session creation failed: {exc}") from exc


def get_with_curl(
    url: str,
    config: SettingsConfig | None = None,
    session: curl_requests.Session | None = None,
    timeout: int | None = None,
    headers: dict | None = None,
    **kwargs: Any,
) -> curl_requests.models.Response | requests.Response:
    """
    Perform a GET request using curl_cffi (preferred) with fallback to requests.

    Args:
        url: Target URL
        config: SettingsConfig (for timeout, user-agent, etc.)
        session: Optional pre-created curl session
        timeout: Override timeout
        headers: Additional headers

    Returns:
        requests.Response-like object

    Raises:
        NetworkError: on failure
    """
    config = config or SettingsConfig()
    timeout = timeout or config.timeout

    use_session = session

    # Create session if not provided
    if use_session is None:
        try:
            use_session = create_curl_session(config=config, timeout=timeout)
        except Exception:
            logger.warning("curl_cffi unavailable → falling back to requests")
            use_session = None

    try:
        if use_session and hasattr(use_session, "get"):  # curl_cffi session
            resp = use_session.get(
                url,
                headers=headers,
                allow_redirects=True,
                timeout=timeout,
                **kwargs,
            )
        else:
            # Fallback to plain requests
            resp = requests.get(
                url,
                headers=headers or {"User-Agent": config.user_agent},
                timeout=timeout,
                allow_redirects=True,
                **kwargs,
            )

        # resp.raise_for_status()
        return resp

    except Exception as e:
        logger.error(f"GET failed for {url}: {type(e).__name__}: {e}")
        raise NetworkError(f"Failed to fetch {url}", url=url) from e
