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
import time
from typing import Any

import aiohttp
from curl_cffi import requests as curl_requests
from seri_utils.config import SettingsConfig
from seri_utils.constant import _HTTP_400_BAD_REQUEST_ERROR
from seri_utils.error import NetworkError
from seri_utils.utils import is_text_html

logger = logging.getLogger(__name__)

# Try to import curl_cffi, but don't fail if it's not available
try:
    HAS_CURL_CFFI = bool(curl_requests)
except ImportError:
    HAS_CURL_CFFI = False
    logger.info("curl-cffi not available, will use aiohttp only")


async def rate_limit(domain: str, last_fetch: dict, lock: asyncio.Lock, rate_sec: float):
    """Enforce rate limiting per domain"""
    if not domain:
        logger.warning("rate_limit called with empty domain")
        return

    if rate_sec <= 0:
        return  # No rate limiting

    try:
        async with lock:
            now = time.time()
            if domain in last_fetch:
                elapsed = now - last_fetch[domain]
                if elapsed < rate_sec:
                    wait_time = rate_sec - elapsed
                    logger.debug(f"Rate limiting {domain}: waiting {wait_time:.2f}s")
                    await asyncio.sleep(wait_time)
            last_fetch[domain] = time.time()
    except Exception as e:
        logger.error(f"Rate limit check failed for {domain}: {e}")
        # Continue anyway - don't block the crawl


async def fetch_page(
    session: Any,
    url: str,
    config: SettingsConfig
) -> tuple[bytes, int, str, str] | None:
    """
    Fetch a page using the provided session (curl-cffi or aiohttp).

    Returns:
        tuple[bytes, int, str, str] | None: (content, status, final_url, content_type) or None on failure

    Raises:
        NetworkError: On unrecoverable network errors
    """
    if not url:
        logger.error("fetch_page called with empty URL")
        return None

    if not url.startswith(("http://", "https://")):
        logger.error(f"Invalid URL scheme: {url}")
        return None

    try:
        headers = {
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "en-US,en;q=0.9",
        }

        # Try curl-cffi first if available and session is CurlAsyncSession
        if HAS_CURL_CFFI and isinstance(session, curl_requests.AsyncSession):
            return await _fetch_with_curl(session, url, config, headers)

        # Use aiohttp
        elif isinstance(session, aiohttp.ClientSession):
            return await _fetch_with_aiohttp(session, url, config, headers)

        else:
            logger.error(f"Unknown session type: {type(session).__name__}")
            return None

    except TimeoutError:
        logger.warning(f"Timeout fetching {url}")
        return None

    except NetworkError:
        raise  # Re-raise NetworkError

    except Exception as e:
        logger.error(f"Unexpected error fetching {url}: {type(e).__name__}: {e}")
        return None


async def _fetch_with_curl(
    session: Any,
    url: str,
    config: SettingsConfig,
    headers: dict
) -> tuple[bytes, int, str, str] | None:
    """Fetch using curl-cffi session"""
    try:
        logger.debug(f"Fetching with curl-cffi: {url}")

        resp = await session.get(
            url,
            allow_redirects=True,
            headers=headers,
            timeout=config.timeout
        )

        final_url = str(resp.url)
        content_type = resp.headers.get("Content-Type", "").lower()
        status = resp.status_code
        content = resp.content  # bytes

        return await _process_response(content, status, final_url, content_type, config, url)

    except Exception as e:
        logger.warning(f"curl-cffi fetch failed for {url}: {e}")
        # Let caller handle fallback
        raise NetworkError(f"curl-cffi fetch failed: {e}", url=url) from e


async def _fetch_with_aiohttp(
    session: aiohttp.ClientSession,
    url: str,
    config: SettingsConfig,
    headers: dict
) -> tuple[bytes, int, str, str] | None:
    """Fetch using aiohttp session"""
    try:
        logger.debug(f"Fetching with aiohttp: {url}")

        timeout = aiohttp.ClientTimeout(
            total=config.timeout,
            connect=min(5, config.timeout),
            sock_read=config.timeout
        )

        async with session.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers=headers
        ) as resp:
            final_url = str(resp.url)
            content_type = resp.headers.get("Content-Type", "").lower()
            status = resp.status

            # Stream content to avoid loading huge files into memory
            content = bytearray()
            async for chunk in resp.content.iter_chunked(8192):
                content.extend(chunk)
                if len(content) > config.max_response_size:
                    logger.warning(
                        f"Response too large for {url}: {len(content)} > {config.max_response_size}"
                    )
                    return None

            content = bytes(content)

        return await _process_response(content, status, final_url, content_type, config, url)

    except aiohttp.ClientError as e:
        logger.warning(f"aiohttp client error for {url}: {e}")
        raise NetworkError(f"HTTP client error: {e}", url=url) from e

    except TimeoutError:
        logger.warning(f"Request timeout for {url}")
        return None

    except Exception as e:
        logger.error(f"Unexpected aiohttp error for {url}: {e}")
        raise NetworkError(f"Fetch failed: {e}", url=url) from e


async def _process_response(
    content: bytes,
    status: int,
    final_url: str,
    content_type: str,
    config: SettingsConfig,
    original_url: str
) -> tuple[bytes, int, str, str] | None:
    """Process and validate the fetched response"""

    # Check status code
    if status >= _HTTP_400_BAD_REQUEST_ERROR:
        logger.info(f"HTTP {status} for {original_url}")
        return None

    # Check content size
    if len(content) > config.max_response_size:
        logger.warning(
            f"Content too large for {original_url}: "
            f"{len(content)} bytes > {config.max_response_size}"
        )
        return None

    if len(content) == 0:
        logger.warning(f"Empty response for {original_url}")
        return None

    # Check if it's a PDF
    is_pdf = (
        "application/pdf" in content_type or
        final_url.lower().endswith(".pdf") or
        content[:4] == b'%PDF'  # PDF magic number
    )

    # If not PDF, verify it's HTML
    if not is_pdf and not is_text_html(content_type):
        logger.debug(
            f"Skipping non-HTML/PDF content for {original_url}: {content_type}"
        )
        return None

    logger.info(
        f"Successfully fetched {original_url} -> {final_url} "
        f"({len(content)} bytes, {content_type}, HTTP {status})"
    )

    return content, status, final_url, content_type


async def create_aiohttp_session(config: SettingsConfig) -> aiohttp.ClientSession:
    """Create a properly configured aiohttp session"""
    try:
        connector = aiohttp.TCPConnector(
            limit=20,
            limit_per_host=5,
            ttl_dns_cache=300,
            enable_cleanup_closed=True,
            force_close=False,  # Enable keepalive
            ssl=True  # Verify SSL by default
        )

        timeout = aiohttp.ClientTimeout(
            total=config.timeout,
            connect=5,
            sock_read=config.timeout
        )

        session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={"User-Agent": config.user_agent}
        )

        logger.debug("Created aiohttp session")
        return session

    except Exception as e:
        logger.error(f"Failed to create aiohttp session: {e}")
        raise RuntimeError(f"Cannot create HTTP session: {e}") from e


async def create_curl_session(config: SettingsConfig) -> Any:
    """Create a curl-cffi session if available"""
    if not HAS_CURL_CFFI:
        raise RuntimeError("curl-cffi is not installed")

    try:
        session = curl_requests.AsyncSession(
            impersonate="chrome110",
            timeout=config.timeout,
            headers={"User-Agent": config.user_agent}
        )
        logger.debug("Created curl-cffi session with Chrome 110 impersonation")
        return session

    except Exception as e:
        logger.error(f"Failed to create curl-cffi session: {e}")
        raise RuntimeError(f"Cannot create curl-cffi session: {e}") from e
