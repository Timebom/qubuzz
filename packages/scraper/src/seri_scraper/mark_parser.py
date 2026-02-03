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
Lightweight document parser replacement focused on small size + good markdown quality.
Primary backend: pymupdf4llm (fast, tiny footprint, clean markdown)
"""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Try preferred lightweight backend first
HAS_PYMUPDF4LLM = False
HAS_PYMUPDF = False

try:
    import pymupdf4llm
    HAS_PYMUPDF4LLM = True
except ImportError:
    pass

try:
    import fitz  # pymupdf
    HAS_PYMUPDF = True
except ImportError:
    pass


class LightParser:
    """
    Minimal parser prioritizing small size and decent markdown quality.
    Uses pymupdf4llm when available → falls back to raw pymupdf text extraction.
    """

    def parse_bytes(self, raw_bytes: bytes, filename: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] = {
            "markdown": "",
            "json_structure": None,
            "title": "",
            "page_count": 0,
            "error": None,
        }

        if HAS_PYMUPDF4LLM:
            try:
                # pymupdf4llm.to_markdown can take path or bytes via doc
                md_text = pymupdf4llm.to_markdown(raw_bytes)
                result["markdown"] = md_text.strip()

                # Very rough page estimation from markdown
                result["page_count"] = max(1, len(md_text.split("\f")) if "\f" in md_text else md_text.count("\n\n") // 40 + 1)

                # Try to guess title from first heading
                lines = md_text.splitlines()
                for line in lines[:10]:
                    if line.startswith("# "):
                        result["title"] = line[2:].strip()
                        break
                if not result["title"] and lines:
                    result["title"] = lines[0].strip()

                logger.debug(f"pymupdf4llm success → {len(md_text)} chars, title: {result['title']}")
                return result

            except Exception as e:
                logger.warning(f"pymupdf4llm failed: {e} → falling back to raw text")
                result["error"] = str(e)

        # Fallback: pure pymupdf text extraction (still small & fast)
        if HAS_PYMUPDF:
            try:
                import fitz
                doc = fitz.open(stream=raw_bytes, filetype="pdf")
                text_parts = []
                for page in doc:
                    text_parts.append(page.get_text("text"))
                raw_text = "\n\n".join(text_parts)

                result["markdown"] = raw_text.strip()
                result["page_count"] = doc.page_count
                result["title"] = doc.metadata.get("title", "") or ""

                logger.debug(f"pymupdf fallback → {len(raw_text)} chars")
                return result

            except Exception as e:
                logger.error(f"pymupdf fallback also failed: {e}")
                result["error"] = str(e)

        # Absolute last resort
        try:
            text = raw_bytes.decode("utf-8", errors="replace")
            result["markdown"] = text
            result["error"] = "used raw decode fallback"
        except Exception:
            result["error"] = "complete failure to extract text"

        return result

    def parse_html(self, html_str: str, url: str | None = None) -> dict[str, Any]:
        # For HTML we keep it simple — no heavy processing needed in your crawler
        return {
            "markdown": html_str,  # or add markdownify later if you want
            "json_structure": json.dumps({"source": "html", "url": url or ""}),
            "title": "",  # you already extract title via BeautifulSoup
            "page_count": 1,
            "error": None,
        }


def get_custom_parser() -> LightParser:
    """Factory – returns the lightweight parser instance"""
    return LightParser()


# For drop-in replacement with your old docling-style calls
get_mark_parser = get_custom_parser
