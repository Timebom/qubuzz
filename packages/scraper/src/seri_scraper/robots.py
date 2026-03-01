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

import asyncio
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import OrderedDict
from functools import lru_cache

import aiohttp
from seri_utils.constant import (
    _HTTP_400_BAD_REQUEST_ERROR,
    _HTTP_404_NOT_FOUND_ERROR,
    _HTTP_500_INTERNAL_SERVER_ERROR,
    _MAX_CACHE_SIZE,
)

logger = logging.getLogger(__name__)

# Simple async cache for robots.txt content keyed by robots_url
_robots_cache = OrderedDict()
_robots_cache_lock = asyncio.Lock()


@lru_cache(maxsize=128)  # Increased cache size
def can_fetch(
    url: str,
    user_agent: str = "SeriBot",
    timeout: float = 5.0,
    max_retries: int = 2
) -> bool:
    """
    Check robots.txt for a URL (synchronous version).

    Returns:
        bool: True if allowed or if robots.txt is unreachable (fail-open).

    Note: This is a blocking call. Use acan_fetch for async contexts.
    """
    if not url:
        logger.warning("can_fetch called with empty URL")
        return False

    try:
        parsed = urllib.parse.urlparse(url=url)
    except Exception as e:
        logger.error(f"Invalid URL for robots.txt check: {url}: {e}")
        return False

    if not parsed.scheme or not parsed.netloc:
        logger.warning(f"Invalid URL structure: {url}")
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    try:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)

        for attempt in range(max_retries + 1):
            try:
                req = urllib.request.Request(
                    robots_url,
                    headers={"User-Agent": user_agent}
                )
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    content = response.read().decode("utf-8", errors="ignore")
                    rp.parse(content.splitlines())

                allowed = rp.can_fetch(useragent=user_agent, url=url)

                if not allowed:
                    logger.info(f"robots.txt blocks {url} for {user_agent}")

                return allowed

            except urllib.error.HTTPError as e:
                if e.code == _HTTP_404_NOT_FOUND_ERROR:
                    # No robots.txt = allowed
                    logger.debug(f"No robots.txt found for {parsed.netloc} (404)")
                    return True
                elif e.code >= _HTTP_500_INTERNAL_SERVER_ERROR and attempt < max_retries:
                    # Retry on server errors
                    logger.warning(f"Server error {e.code} fetching robots.txt, retry {attempt + 1}")
                    time.sleep(2 ** attempt)
                    continue
                else:
                    # Other errors = fail-open
                    logger.debug(f"HTTP {e.code} for robots.txt at {robots_url}")
                    return True

            except urllib.error.URLError as e:
                if attempt < max_retries:
                    logger.warning(f"Network error fetching robots.txt: {e}, retry {attempt + 1}")
                    time.sleep(2 ** attempt)
                    continue
                else:
                    logger.debug(f"robots.txt unreachable for {parsed.netloc}: {e}")
                    return True  # Fail-open

            except Exception as e:
                if attempt == max_retries:
                    logger.warning(f"Error parsing robots.txt for {parsed.netloc}: {e}")
                    return True  # Fail-open on parse errors
                time.sleep(2 ** attempt)

        # Should not reach here, but fail-open if we do
        return True

    except Exception as e:
        logger.error(f"Unexpected error in can_fetch for {url}: {e}")
        return True  # Fail-open on unexpected errors


async def acan_fetch(
    url: str,
    user_agent: str = "SeriBot",
    timeout: float = 5.0,
    max_retries: int = 2,
) -> bool:
    """
    Async-friendly robots.txt check using aiohttp.

    Returns:
        bool: True if allowed or if robots.txt is unreachable (fail-open),
              mirroring the semantics of can_fetch but without blocking the event loop.
    """
    if not url:
        logger.warning("acan_fetch called with empty URL")
        return False

    try:
        parsed = urllib.parse.urlparse(url=url)
    except Exception as e:
        logger.error(f"Invalid URL for async robots.txt check: {url}: {e}")
        return False

    if not parsed.scheme or not parsed.netloc:
        logger.warning(f"Invalid URL structure for robots.txt: {url}")
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    # Fast path: check async cache under a lock
    async with _robots_cache_lock:
        if robots_url in _robots_cache:
            rp = _robots_cache[robots_url]
            try:
                allowed = rp.can_fetch(useragent=user_agent, url=url)
                logger.debug(f"Cache hit for robots.txt: {robots_url} -> {allowed}")
                return allowed
            except Exception as e:
                logger.warning(f"Error using cached robots.txt: {e}")
                # Remove bad cache entry
                del _robots_cache[robots_url]

    # Slow path: fetch and parse robots.txt
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)

    for attempt in range(max_retries + 1):
        try:
            timeout_cfg = aiohttp.ClientTimeout(total=timeout, connect=timeout/2)

            async with (
                aiohttp.ClientSession(
                    timeout=timeout_cfg,
                    headers={"User-Agent": user_agent}
                ) as session,
                session.get(robots_url) as response
            ):
                # Handle various HTTP status codes
                if response.status == _HTTP_400_BAD_REQUEST_ERROR:
                    logger.debug(f"No robots.txt found for {parsed.netloc} (404)")
                    # Cache the empty parser so we don't retry
                    async with _robots_cache_lock:
                        await _manage_cache_size_safe()
                        _robots_cache[robots_url] = rp
                    return True

                elif response.status >= _HTTP_500_INTERNAL_SERVER_ERROR:
                    if attempt < max_retries:
                        logger.warning(
                            f"Server error {response.status} for robots.txt, "
                            f"retry {attempt + 1}/{max_retries}"
                        )
                        await asyncio.sleep(2 ** attempt)
                        continue
                    else:
                        logger.warning(f"Persistent server error for robots.txt at {robots_url}")
                        return True  # Fail-open

                elif response.status >= _HTTP_400_BAD_REQUEST_ERROR:
                    logger.debug(f"HTTP {response.status} for robots.txt at {robots_url}")
                    # Cache and fail-open
                    async with _robots_cache_lock:
                        await _manage_cache_size_safe()
                        _robots_cache[robots_url] = rp
                    return True

                # Success - parse the content
                text = await response.text(errors="ignore")
                rp.parse(text.splitlines())

            # Store in async cache
            async with _robots_cache_lock:
                await _manage_cache_size_safe()
                _robots_cache[robots_url] = rp

            allowed = rp.can_fetch(useragent=user_agent, url=url)

            if not allowed:
                logger.info(f"robots.txt blocks {url} for {user_agent}")

            return allowed

        except TimeoutError:
            if attempt < max_retries:
                logger.warning(
                    f"Timeout fetching robots.txt for {parsed.netloc}, "
                    f"retry {attempt + 1}/{max_retries}"
                )
                await asyncio.sleep(2 ** attempt)
                continue
            else:
                logger.debug(f"Timeout fetching robots.txt for {parsed.netloc}")
                return True  # Fail-open

        except aiohttp.ClientError as e:
            if attempt < max_retries:
                logger.warning(
                    f"Network error fetching robots.txt: {e}, "
                    f"retry {attempt + 1}/{max_retries}"
                )
                await asyncio.sleep(2 ** attempt)
                continue
            else:
                logger.debug(f"robots.txt unreachable for {parsed.netloc}: {e}")
                return True  # Fail-open

        except Exception as e:
            if attempt == max_retries:
                logger.warning(f"Unexpected error fetching robots.txt for {parsed.netloc}: {e}")
                return True  # Fail-open

            await asyncio.sleep(2 ** attempt)

    # Defensive: if loop exits unexpectedly, default to fail-open
    logger.warning(f"Unexpected exit from robots.txt check for {url}, allowing by default")
    return True


def _manage_cache_size():
    """Remove oldest entries if cache is too large (must be called with lock held)"""
    while len(_robots_cache) >= _MAX_CACHE_SIZE:
        oldest = next(iter(_robots_cache))
        del _robots_cache[oldest]
        logger.debug(f"Evicted old robots.txt cache entry: {oldest}")

async def _manage_cache_size_safe():
    async with _robots_cache_lock:
        while len(_robots_cache) >= _MAX_CACHE_SIZE:
            _robots_cache.popitem(last=False) # Efficiently removes the oldest entry
        logger.debug("Evicted old robots.txt cache entry")

def clear_robots_cache():
    """Clear the robots.txt cache (useful for testing)"""
    global _robots_cache
    _robots_cache.clear()
    can_fetch.cache_clear()
    logger.info("Cleared robots.txt cache")
