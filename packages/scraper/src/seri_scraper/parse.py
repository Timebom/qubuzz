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
Simple synchronous HTML content processor.
Extracts title, plain text, and clean markdown.
"""

import logging

from bs4 import BeautifulSoup
from seri_utils.error import ParsingError
from seri_utils.utils import extract_text, is_text_html

from .html_to_markdown import html_to_markdown

logger = logging.getLogger(__name__)

# Reasonable limit to avoid memory issues with very large pages
MAX_HTML_SIZE_FOR_FULL_PARSE = 5_000_000  # ~5 MB


def process_content(
    raw_bytes: bytes,
    final_url: str,
    content_type: str
) -> dict:
    """
    Process fetched raw content (expected to be HTML).

    Returns:
        dict with:
          - title: str
          - plain_text: str
          - markdown: str | None

    Raises:
        ParsingError: on decode failure, invalid content, etc.
    """
    result = {
        "title": "",
        "plain_text": "",
        "markdown": None,
    }

    if not raw_bytes:
        logger.warning(f"Empty content received for {final_url}")
        return result

    if not final_url:
        raise ParsingError("Missing final_url", url="<unknown>")

    if not is_text_html(content_type):
        logger.debug(f"Non-HTML content type skipped: {content_type}")
        raise ParsingError(f"Unsupported content type: {content_type}", url=final_url)

    try:
        # Try common encodings
        html_str = None
        for encoding in ['utf-8', 'iso-8859-1', 'windows-1252']:
            try:
                html_str = raw_bytes.decode(encoding, errors='replace')
                break
            except UnicodeDecodeError:
                continue

        if not html_str:
            raise ParsingError("Could not decode HTML with any common encoding", url=final_url)

        if not html_str.strip():
            logger.warning(f"Empty decoded HTML for {final_url}")
            return result

        # Parse with BeautifulSoup
        soup = BeautifulSoup(html_str, "lxml")

        # Title extraction (priority: <title>, og:title, first <h1>)
        if soup.title and soup.title.string:
            result["title"] = soup.title.string.strip()
        else:
            og_title = soup.find("meta", property="og:title")
            if og_title and og_title.get("content"):
                result["title"] = og_title["content"].strip()
            else:
                h1 = soup.find("h1")
                if h1:
                    result["title"] = h1.get_text(strip=True)[:120]

        # Plain text
        if len(html_str) <= MAX_HTML_SIZE_FOR_FULL_PARSE:
            try:
                result["plain_text"] = extract_text(soup)
            except Exception:
                result["plain_text"] = soup.get_text(separator="\n", strip=True)
        else:
            logger.info(f"Large HTML ({len(html_str)} bytes) → using simple extraction")
            result["plain_text"] = soup.get_text(separator="\n", strip=True)[:150_000]

        # Markdown (using improved converter)
        try:
            md = html_to_markdown(
                source=html_str,
                base_url=final_url,
                max_heading_level=4,
                prefer_content_only=True
            )
            if md.strip():
                result["markdown"] = md
                logger.debug(f"Generated markdown: {len(md):,} chars")
            else:
                logger.warning(f"Markdown converter returned empty result for {final_url}")
        except Exception as e:
            logger.error(f"Markdown conversion failed for {final_url}: {e}")
            result["markdown"] = None  # fallback to plain_text if needed later

        logger.info(
            f"Parsed {final_url}: title='{result['title'][:60]}...', "
            f"plain_text={len(result['plain_text']):,} chars"
        )

        return result

    except ParsingError:
        raise

    except Exception as e:
        msg = f"Unexpected parsing error for {final_url}: {type(e).__name__}: {e}"
        logger.error(msg)
        raise ParsingError(msg, url=final_url) from e


def validate_parsed_content(parsed: dict, url: str) -> bool:
    """Quick check if we got something useful"""
    if not isinstance(parsed, dict):
        return False
    has_content = bool(
        parsed.get("plain_text") or
        parsed.get("markdown")
    )
    if not has_content:
        logger.warning(f"Parsed content empty for {url}")
    return has_content
