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
import io
import json
import logging
import warnings
from typing import Any

import pymupdf4llm
import weasyprint

logger = logging.getLogger(__name__)

class LightParser:
    """
    Minimal parser using pymupdf4llm for high-quality markdown output.
    """
    warnings.warn("`mark_parser` is deprecated. Use `html_to_markdown` instead.",
                      category=DeprecationWarning,
                      stacklevel=2)
    def parse_bytes(self, raw_bytes: bytes, filename: str | None = None) -> dict[str, Any]:
        """
        Parse PDF bytes into structured markdown using pymupdf4llm.

        Args:
            raw_bytes: PDF file content as bytes
            filename: Optional filename for context

        Returns:
            dict with keys: markdown, json_structure, title, page_count, error
        """
        if not raw_bytes:
            return {
                "markdown": "",
                "json_structure": None,
                "title": "",
                "page_count": 0,
                "error": "Empty bytes provided",
            }

        # Parse using pymupdf4llm
        md_result = pymupdf4llm.to_markdown(raw_bytes)

        if not md_result:
            return {
                "markdown": "",
                "json_structure": None,
                "title": "",
                "page_count": 0,
                "error": "pymupdf4llm returned empty markdown",
            }

        # Handle both str and List[Dict] return types
        if isinstance(md_result, str):
            md_text = md_result
        else:
            # List[Dict] - join all text content
            md_parts = []
            for item in md_result:
                if isinstance(item, dict) and 'text' in item:
                    md_parts.append(item['text'])
                elif isinstance(item, str):
                    md_parts.append(item)
            md_text = '\n\n'.join(md_parts)

        page_count = self._estimate_page_count(md_text)
        title = self._extract_title_from_markdown(md_text)

        logger.debug(
            f"pymupdf4llm success: {len(md_text)} chars, "
            f"{page_count} pages, title='{title}'"
        )

        return {
            "markdown": md_text.strip(),
            "json_structure": None,
            "title": title,
            "page_count": page_count,
            "error": None,
        }

    def parse_html(self, html_str: str, url: str | None = None) -> dict[str, Any]:
        """
        Convert HTML string to PDF via weasyprint, then extract markdown via pymupdf4llm.

        Args:
            html_str: HTML content as string
            url: Optional base URL for relative resources

        Returns:
            dict with markdown, json_structure, title, page_count, error
        """
        if not html_str:
            return {
                "markdown": "",
                "json_structure": None,
                "title": "",
                "page_count": 0,
                "error": "Empty HTML string",
            }

        try:
            # Convert HTML to PDF bytes using weasyprint
            pdf_buffer = io.BytesIO()
            weasyprint.HTML(string=html_str, base_url=url).write_pdf(pdf_buffer)
            pdf_bytes = pdf_buffer.getvalue()

            if not pdf_bytes:
                return {
                    "markdown": "",
                    "json_structure": None,
                    "title": "",
                    "page_count": 0,
                    "error": "weasyprint generated empty PDF",
                }

            # Extract markdown from generated PDF using pymupdf4llm
            metadata = {
                "source": "html",
                "url": url or "",
                "html_length": len(html_str),
                "pdf_length": len(pdf_bytes),
            }

            pdf_result = self.parse_bytes(pdf_bytes)
            pdf_result["json_structure"] = json.dumps(metadata)

            logger.debug(
                f"HTML→PDF→markdown success: {len(pdf_result['markdown'])} chars, "
                f"{pdf_result['page_count']} pages"
            )

            return pdf_result

        except Exception as e:
            logger.error(f"HTML→PDF conversion failed: {e}")
            return {
                "markdown": "",
                "json_structure": None,
                "title": "",
                "page_count": 0,
                "error": f"HTML processing failed: {str(e)}",
            }

    def _estimate_page_count(self, markdown: str) -> int:
        """Estimate page count from markdown text"""
        if not markdown:
            return 0

        if "\f" in markdown:
            return max(1, len(markdown.split("\f")))

        char_count = len(markdown)
        return max(1, char_count // 3000)

    def _extract_title_from_markdown(self, markdown: str) -> str:
        """Extract title from markdown (first heading or first line)"""
        if not markdown:
            return ""

        lines = markdown.splitlines()

        for line in lines[:10]:
            if line.strip().startswith("# "):
                return line[2:].strip()[:200]

        for line in lines[:5]:
            if line and not line.strip().startswith("#"):
                return line[:200]

        return ""

    def is_available(self) -> bool:
        """Check if pymupdf4llm is available"""
        try:
            return (bool(pymupdf4llm) and bool(weasyprint))
        except ImportError:
            return False

    def get_info(self) -> dict[str, Any]:
        """Get backend information"""
        info = {"available": self.is_available()}
        try:
            info["pymupdf4llm"] = bool(pymupdf4llm)
        except ImportError:
            info["pymupdf4llm"] = False
        try:
            info["weasyprint"] = bool(weasyprint)
        except ImportError:
            info["weasyprint"] = False
        return info


def get_custom_parser() -> LightParser:
    """Factory – returns the lightweight parser instance"""
    return LightParser()


# For drop-in replacement
get_mark_parser = get_custom_parser
