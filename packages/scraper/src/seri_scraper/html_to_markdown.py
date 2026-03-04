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
Improved HTML → Markdown converter
Features:
- Clean tables (pipe style when possible)
- Normalized headings (avoid too many #)
- Code block language detection
- Relative → absolute URLs
- Boilerplate reduction
- YouTube / common embed handling
"""

import logging
import re
from typing import cast
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from markdown_it.utils import OptionsDict
from markdownify import markdownify
from seri_utils.config import SettingsConfig, settings
from seri_utils.error import NetworkError

from .http_utils import get_with_curl

logger = logging.getLogger(__name__)
MD = MarkdownIt(
    "commonmark",
    {
        "typographer": True,       # smart quotes, dashes, etc.
        "html": False,             # don't allow raw HTML
        "linkify": True,           # auto-convert plain URLs
        "typographic": True,
    }
)

def html_to_markdown(
    source: str,
    base_url: str | None = None,
    max_heading_level: int = 4,
    prefer_content_only: bool = True,
    config: SettingsConfig | None = None,
) -> str:
    """
    Convert HTML (URL or string) to clean Markdown.

    Args:
        source: Either a URL (http/https) or raw HTML string
        base_url: Base URL for resolving relative links/images (auto-detected from source if URL)
        max_heading_level: Cap heading depth (e.g. 4 → #### max)
        prefer_content_only: Try to extract main content (skip nav, footer, etc.)
        config: Optional SettingsConfig for fetch timeout/user-agent

    Returns:
        Clean markdown string (or error comment if failed)
    """
    config = config or settings

    # Step 1: Get HTML content
    if source.startswith(("http://", "https://")):
        html = _fetch_html_from_url(source, config)
        if not html:
            return f"<!-- Failed to fetch HTML from {source} -->"
        if base_url is None:
            base_url = source.rstrip("/") + "/"
    else:
        # Assume it's already HTML string
        html = source

    if not html.strip():
        return "<!-- Empty HTML content -->"

    # Step 2: Clean and parse
    soup = _clean_soup(html, prefer_content_only=prefer_content_only)

    # Step 3: Core conversion
    md = markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["script", "style", "noscript", "iframe", "form"],
        autolinks=True,
    )

    # Step 4: Post-processing
    md = _normalize_headings(md, max_level=max_heading_level)
    md = _improve_tables(md)
    md = _normalize_code_blocks(md)
    if base_url:
        md = _absolutize_links_and_images(md, base_url)
    md = _clean_whitespace_and_boilerplate(md)
    md = normalize_markdown(md)

    return md.strip()


def _fetch_html_from_url(url: str, config: SettingsConfig) -> str | None:
    """Internal helper: fetch HTML using get_with_curl"""
    try:
        resp = get_with_curl(
            url=url,
            config=config,
            timeout=config.timeout,
        )
        content_type = resp.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type:
            logger.warning(f"Non-HTML content-type for {url}: {content_type}")
            return None

        return resp.text  # decoded string

    except NetworkError as e:
        logger.error(f"Failed to fetch {url}: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected fetch error for {url}: {e}")
        return None


def _clean_soup(html: str, prefer_content_only: bool = True) -> BeautifulSoup:
    soup = BeautifulSoup(html, "lxml")

    # Remove obvious junk
    for tag in soup(["script", "style", "noscript", "iframe", "form", "input", "svg"]):
        tag.decompose()

    if prefer_content_only:
        # Heuristic: pick largest plausible main content block
        candidates = soup.find_all(["article", "main", "div"], class_=re.compile(
            r"(content|post|article|entry|body|page|story|text)"
        ))
        if candidates:
            best = max(candidates, key=lambda el: len(el.get_text(strip=True)))
            soup = BeautifulSoup(str(best), "lxml")

    return soup


def _normalize_headings(md: str, max_level: int = 4) -> str:
    lines = []
    shift = 0
    for line in md.splitlines():
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            content = line.lstrip("# ").strip()
            if content:
                if shift == 0 and level > 1:
                    shift = level - 1
                new_level = max(1, min(max_level, level - shift))
                lines.append("#" * new_level + " " + content)
            else:
                lines.append(line)
        else:
            lines.append(line)
    return "\n".join(lines)


def _improve_tables(md: str) -> str:
    def fmt(match):
        block = match.group(0).strip()
        rows = [r.strip() for r in block.splitlines() if r.strip()]
        if len(rows) < 2:
            return block
        cells_per_row = [len(re.findall(r'(?<!\\)\|', r)) + 1 for r in rows]
        if len(set(cells_per_row)) != 1:
            return block
        header = rows[0]
        sep = "|".join(["---"] * cells_per_row[0])
        return f"{header}\n{sep}\n" + "\n".join(rows[1:])

    return re.sub(r'(?m)^\|.*\|\s*\n(?:\|.*\|\s*\n)+', fmt, md)


def _normalize_code_blocks(md: str) -> str:
    def repl(m):
        lang = (m.group(1) or "").strip().lower()
        code = m.group(2).strip()
        if not lang:
            first_line = code.split("\n", 1)[0].lower()
            if "import " in first_line or "def " in first_line:
                lang = "python"
            elif "function " in first_line or "const " in first_line:
                lang = "javascript"
        return f"```{lang}\n{code}\n```"

    return re.sub(r"```(\S*?)?\s*\n(.*?)\n```", repl, md, flags=re.DOTALL | re.MULTILINE)


def _absolutize_links_and_images(md: str, base_url: str) -> str:
    def link_repl(m):
        text, url = m.groups()
        if "://" in url or url.startswith(("#", "mailto:", "tel:", "data:")):
            return m.group(0)
        return f"[{text}]({urljoin(base_url, url)})"

    def img_repl(m):
        alt, src = m.groups()
        if "://" in src or src.startswith(("data:", "#")):
            return m.group(0)
        return f"![{alt}]({urljoin(base_url, src)})"

    md = re.sub(r'\[([^\]]*)\]\(([^)]+)\)', link_repl, md)
    md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', img_repl, md)
    return md


def _clean_whitespace_and_boilerplate(md: str) -> str:
    md = re.sub(r'\n{3,}', '\n\n', md)          # collapse many blanks
    md = "\n".join(line.rstrip() for line in md.splitlines())

    # Rough skip of noisy footers/comments
    lines = md.splitlines()
    filtered = []
    skip_patterns = [
        r"^(share|posted on|tags:|category:|author:|read (more|next)|comments?\s*$)",
        r"^\s*[\-\*•]+\s*(facebook|twitter|linkedin|email|print|whatsapp)",
    ]
    for line in lines:
        stripped = line.strip().lower()
        if any(re.search(p, stripped) for p in skip_patterns):
            continue
        filtered.append(line)
    return "\n".join(filtered).strip()

def normalize_markdown(md: str) -> str:
    """
    Final normalization pass using markdown-it-py.
    Ensures clean, consistent, render-friendly markdown.
    Removes excessive blanks, fixes broken structures, applies typography.
    """
    if not md.strip():
        return ""

    # Quick pre-pass: collapse many blank lines + trailing spaces
    md = re.sub(r'\n{3,}', '\n\n', md)
    md = "\n".join(line.rstrip() for line in md.splitlines())

    try:
        # Render → re-parse → render again
        # This fixes many structural issues (broken lists, tables, etc.)
        html = MD.render(md)
        tokens = MD.parse(html)
        normalized_md = MD.renderer.render(tokens, cast(OptionsDict, {}), {})
    except Exception as e:
        # In case of any rare parsing crash, return the pre-cleaned version
        # (should almost never happen with markdown-it-py)
        logger.debug(f"markdown-it normalization failed: {e}")
        normalized_md = md

    # One last pass: ensure no trailing blank lines, consistent newlines
    normalized_md = normalized_md.strip()
    if normalized_md:
        normalized_md += "\n"

    return normalized_md

def main():
    import sys
    if len(sys.argv) < 2:
        print("Usage: python html_to_markdown.py <url-or-file> [output.md]")
        sys.exit(1)

    source = sys.argv[1]
    out_file = sys.argv[2] if len(sys.argv) > 2 else None

    md = html_to_markdown(source)
    if out_file:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"Saved to: {out_file}")
    else:
        print(md)


if __name__ == "__main__":
    main()
