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

import logging

from bs4 import BeautifulSoup
from seri_utils.config import SettingsConfig
from seri_utils.constant import _EXTRACT_MAX_HTML_TEXT_LIMIT
from seri_utils.error import ParsingError
from seri_utils.utils import extract_text, is_text_html

from .html_to_markdown import html_to_markdown

logger = logging.getLogger(__name__)


async def process_content(
    raw_bytes: bytes,
    final_url: str,
    content_type: str,
    config: SettingsConfig
) -> dict:
    """
    Process fetched content (HTML) and extract structured data.

    Args:
        raw_bytes: Raw content bytes
        final_url: Final URL after redirects
        content_type: Content-Type header value
        config: Settings configuration

    Returns:
        dict: Parsed content with title, plain_text, markdown, etc.

    Raises:
        ParsingError: On parsing failures
    """
    result = {
        "title": "",
        "plain_text": "",
        "markdown": None,
        "json_structure": None,
        "html_content": None,
        "soup": None,
    }

    if not raw_bytes:
        logger.warning(f"Empty content for {final_url}")
        return result

    # Validate inputs
    if not final_url:
        raise ParsingError("Missing final_url for content processing", url="<unknown>")

    if not is_text_html(content_type):
        logger.debug(f"Skipping non-HTML content: {content_type}")
        raise ParsingError(f"Unsupported content type: {content_type}", url=final_url)

    try:
        return await _process_html(raw_bytes, final_url, content_type, result)

    except ParsingError:
        raise  # Re-raise parsing errors

    except Exception as e:
        logger.error(f"Unexpected error processing content for {final_url}: {e}")
        raise ParsingError(f"Content processing failed: {e}", url=final_url) from e

async def _process_html(
    raw_bytes: bytes,
    final_url: str,
    content_type: str,
    result: dict
) -> dict:
    """Process HTML content"""
    try:
        logger.debug(f"Processing HTML: {final_url}")

        # Decode HTML
        html_str = None
        for encoding in ['utf-8', 'iso-8859-1', 'windows-1252']:
            try:
                html_str = raw_bytes.decode(encoding, errors='replace')
                break
            except Exception:
                continue

        if not html_str:
            raise ParsingError("Failed to decode HTML with any encoding", url=final_url)

        if not html_str.strip():
            logger.warning(f"Empty HTML content for {final_url}")
            return result

        # Parse with BeautifulSoup
        try:
            soup = BeautifulSoup(html_str, "lxml")
        except Exception as e:
            logger.warning(f"lxml parser failed, falling back to html.parser: {e}")
            soup = BeautifulSoup(html_str, "html.parser")

        result["soup"] = soup
        result["html_content"] = html_str

        # Extract title
        if soup.title and soup.title.string:
            result["title"] = soup.title.string.strip()
        else:
            # Try to find title in meta tags
            meta_title = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "title"})
            if meta_title and meta_title.get("content"):
                result["title"] = meta_title["content"].strip()
            else:
                # Use first h1 as fallback
                h1 = soup.find("h1")
                if h1:
                    result["title"] = h1.get_text().strip()[:100]

        # Extract plain text (with size limit to avoid memory issues)
        if len(html_str) < _EXTRACT_MAX_HTML_TEXT_LIMIT:
            try:
                result["plain_text"] = extract_text(soup)
            except Exception as e:
                logger.warning(f"Text extraction failed for {final_url}: {e}")
                # Fallback to simple get_text
                result["plain_text"] = soup.get_text(separator="\n", strip=True)
        else:
            logger.info(
                f"HTML too large for full text extraction ({len(html_str)} bytes), "
                f"using simple extraction"
            )
            result["plain_text"] = soup.get_text(separator="\n", strip=True)[:100000]

        # Optional: Try to enhance with markdown parser
        try:
            md_content = html_to_markdown(
                source=html_str,               # or str(soup) if you prefer already-parsed
                base_url=final_url,
                max_heading_level=4,
                prefer_content_only=True
            )

            if md_content.strip():
                result["markdown"] = md_content
                logger.info(f"Generated markdown via html_to_markdown: {len(md_content):,} chars")
            else:
                logger.warning(f"html_to_markdown returned empty string for {final_url}")

        except Exception as e:
            logger.error(f"html_to_markdown failed for {final_url}: {e}", exc_info=True)
            result["markdown"] = None   # or fallback = result["plain_text"]

        logger.info(
            f"[HTML] Parsed {final_url}: {len(result['plain_text'])} chars, "
            f"title='{result['title'][:50]}...'"
        )

        return result

    except ParsingError:
        raise

    except Exception as e:
        error_msg = f"HTML parsing failed for {final_url}: {type(e).__name__}: {e}"
        logger.error(error_msg)
        raise ParsingError(error_msg, url=final_url) from e


def validate_parsed_content(parsed: dict, url: str) -> bool:
    """
    Validate that parsed content has minimum required data.

    Args:
        parsed: Parsed content dictionary
        url: URL for logging

    Returns:
        bool: True if valid, False otherwise
    """
    if not isinstance(parsed, dict):
        logger.error(f"Invalid parsed content type for {url}: {type(parsed).__name__}")
        return False

    # Check for at least some content
    has_content = bool(
        parsed.get("plain_text") or
        parsed.get("markdown") or
        parsed.get("html_content")
    )

    if not has_content:
        logger.warning(f"Parsed content is empty for {url}")
        return False

    return True
