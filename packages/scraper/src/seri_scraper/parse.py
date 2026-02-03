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

import json
import logging

from bs4 import BeautifulSoup
from seri_utils.config import SettingsConfig
from seri_utils.constant import _EXTRACT_MAX_HTML_TEXT_LIMIT
from seri_utils.error import ParsingError
from seri_utils.utils import extract_text

from .mark_parser import get_mark_parser

logger = logging.getLogger(__name__)

async def process_content(
    raw_bytes: bytes,
    final_url: str,
    content_type: str,
    config: SettingsConfig
) -> dict:
    result = {
        "title": "",
        "plain_text": "",
        "markdown": None,
        "json_structure": None,
        "html_content": None,
        "soup": None,
    }

    is_pdf = "application/pdf" in content_type.lower() or final_url.lower().endswith(".pdf")

    if is_pdf:
        try:
            parser = get_mark_parser()
            parsed = parser.parse_bytes(raw_bytes, filename=final_url.split("/")[-1] or "doc.pdf")

            result["title"] = parsed.get("title", "PDF Document")
            result["markdown"] = parsed.get("markdown", "")
            result["plain_text"] = result["markdown"]
            result["json_structure"] = json.dumps(parsed.get("json", {})) if parsed.get("json") else None

            logger.info(f"[PDF] Parsed → {len(result['plain_text'])} chars")
        except Exception as e:
            logger.error(f"PDF parsing failed {final_url}: {e}")
            raise ValueError("PDF parsing failed") from e

    else:
        # HTML
        try:
            html_str = raw_bytes.decode("utf-8", errors="replace")
            if not html_str:
                return result

            soup = BeautifulSoup(html_str, "lxml")
            result["soup"] = soup

            result["title"] = soup.title.string.strip() if soup.title and soup.title.string else ""
            result["plain_text"] = extract_text(soup) if len(html_str) < _EXTRACT_MAX_HTML_TEXT_LIMIT else ""   # ← adjust limit
            result["html_content"] = html_str

            # Optional Docling enhancement
            try:
                parser = get_mark_parser()
                parsed_html = parser.parse_html(html_str, url=final_url)
                result["markdown"] = parsed_html.get("markdown")
                result["json_structure"] = json.dumps(parsed_html.get("json", {})) if parsed_html.get("json") else None
            except Exception as e:
                logger.debug(f"Docling HTML failed: {e}")

        except Exception as e:
            raise ParsingError(f"HTML parsing failed: {e}", url=final_url) from e

    return result
