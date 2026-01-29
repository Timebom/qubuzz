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
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import OrderedDict
from functools import lru_cache

import aiohttp
from seri_utils.constant import _HTTP_400_BAD_REQUEST_ERROR

# Simple async cache for robots.txt content keyed by robots_url
_robots_cache = OrderedDict()
_robots_cache_lock = asyncio.Lock()

@lru_cache(maxsize=64) # Cache robots.txt per domain for efficiency
def can_fetch(
    url: str,
    user_agent: str = "SeriBot",
    timeout: float = 5.0,
    max_retries: int = 2
) -> bool:
    """
    Check robots.txt for a URL
    Returns True if allowed or if robots.txt is unreachable (fail-open).
    """
    parsed = urllib.parse.urlparse(url=url)
    if not parsed.scheme or not parsed.netloc:
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)

    for attempt in range(max_retries + 1):
        try:
            req = urllib.request.Request(
                robots_url,
                headers={"User-Agent": user_agent}
            )
            with urllib.request.urlopen(req, timeout=timeout) as response:
                rp.parse(response.read().decode("utf-8", errors="ignore").splitlines())
            return rp.can_fetch(useragent=user_agent, url=url)
        except Exception as e:
            if attempt == max_retries:
                logging.debug(f"robots.txt unreachable for {parsed.netloc}: {e}")
                return True # Fail-open
            time.sleep(2)
    return True

async def acan_fetch(
    url: str,
    user_agent: str = "SeriBot",
    timeout: float = 5.0,
    max_retries: int = 2,
) -> bool:
    """
    Async-friendly robots.txt check using aiohttp.

    Returns True if allowed or if robots.txt is unreachable (fail-open),
    mirroring the semantics of can_fetch but without blocking the event loop.
    """
    parsed = urllib.parse.urlparse(url=url)
    if not parsed.scheme or not parsed.netloc:
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    # Fast path: check async cache under a lock
    async with _robots_cache_lock:
        rp = _robots_cache.get(robots_url)

    if rp is not None:
        return rp.can_fetch(user_agent=user_agent, url=url)

    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)

    for attempt in range(max_retries + 1):
        try:
            timeout_cfg = aiohttp.ClientTimeout(total=timeout)
            async with (
                aiohttp.ClientSession(
                    timeout=timeout_cfg,
                    headers={"User-Agent": user_agent}
                ) as session,
                session.get(robots_url) as response
            ):
                # Fail-open on 4xx/5xx but cache the empty parser so we don't retry endlessly
                if response.status >= _HTTP_400_BAD_REQUEST_ERROR:
                    async with _robots_cache_lock:
                        _robots_cache[robots_url] = rp
                    return True
                text = await response.text(errors="ignore")
                rp.parse(text.splitlines())

            # Store in async cache
            async with _robots_cache_lock:
                _robots_cache[robots_url] = rp

            return rp.can_fetch(useragent=user_agent, url=url)

        except Exception as e:
            if attempt == max_retries:
                logging.debug(f"robots.txt unreachable for {parsed.netloc}: {e}")
                # Fail-open on repeated errors, same as can_fetch
                return True

            # Basic backoff between retries
            await asyncio.sleep(2)

    # Defensive: if loop exits unexpectedly, default to fail-open
    return True
