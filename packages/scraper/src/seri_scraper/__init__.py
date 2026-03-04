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
Scraper Layer for SERI:
    - core.py -> scraper bot with robust error handling
    - robots.py -> maintain legal accountability for scraping
    - fetch.py -> HTTP fetching with fallback support
    - parse.py -> content parsing (HTML/PDF)
    - store.py -> database storage with batching
    - http_utils -> curl_cffi based session for searching
"""
from .bloom import BloomFilter
from .core import WebScraper
from .fetch import fetch_page
from .html_to_markdown import html_to_markdown
from .http_utils import (
    BROWSER_HEADERS_POOL,
    async_create_curl_session,
    create_curl_session,
    get_with_curl,
)
from .parse import process_content, validate_parsed_content
from .robots import can_fetch
from .store import PageStorer

__all__ = [
    "BloomFilter",
    "WebScraper",
    "fetch_page",
    "html_to_markdown",
    "BROWSER_HEADERS_POOL",
    "async_create_curl_session",
    "create_curl_session",
    "get_with_curl",
    "process_content",
    "validate_parsed_content",
    "can_fetch",
    "PageStorer",
]
