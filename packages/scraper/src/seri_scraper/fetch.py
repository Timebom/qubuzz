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
import time

import aiohttp
from aiohttp import ClientSession, ClientTimeout
from seri_utils.config import SettingsConfig
from seri_utils.constant import _HTTP_400_BAD_REQUEST_ERROR
from seri_utils.error import NetworkError
from seri_utils.utils import is_text_html


async def rate_limit(domain: str, last_fetch: dict, lock: asyncio.Lock, rate_sec: float):
    if not domain:
        return
    async with lock:
        now = time.time()
        if domain in last_fetch:
            elapsed = now - last_fetch[domain]
            if elapsed < rate_sec:
                await asyncio.sleep(rate_sec - elapsed)
        last_fetch[domain] = time.time()

async def fetch_page(
    session: ClientSession,
    url: str,
    config: SettingsConfig
) -> tuple[bytes, int, str, str] | None:
    # domain = extract_domain(url)
    # rate_limit already called before calling this function

    try:
        timeout = ClientTimeout(total=config.timeout, connect=5, sock_read=config.timeout)

        async with session.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.9",
                "Accept-Encoding": "gzip, deflate"
            }
        ) as resp:
            final_url = str(resp.url)
            content_type = resp.headers.get("Content-Type", "").lower()
            status = resp.status

            if status >= _HTTP_400_BAD_REQUEST_ERROR:
                return None

            is_pdf = (
                "application/pdf" in content_type or
                final_url.lower().endswith(".pdf") or
                "pdf" in resp.headers.get("Content-Disposition", "")
            )

            if not is_pdf and not is_text_html(content_type):
                return None

            content = bytearray()
            async for chunk in resp.content.iter_chunked(8192):
                content.extend(chunk)
                if len(content) > config.max_response_size:
                    return None

            return bytes(content), status, final_url, content_type

    except (aiohttp.ClientError, TimeoutError) as e:
        raise NetworkError(f"Fetch failed: {e}", url=url) from e
    except Exception:
        return None
